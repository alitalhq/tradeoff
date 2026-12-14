"""Binance public market data for the crypto main accounts: no API key, open around the clock.

Two streams per coin: the 24h mini ticker (about once a second) becomes `live_quote`, and closed
one-minute klines become `price_bar`. As with Alpaca, a bar is stored and pushed only once it has
closed; the forming candle is drawn by the browser from the quotes it already receives.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

import httpx
import psycopg

from app.config import Settings, get_settings
from app.db import connect
from app.live.clock import advance_live, utcnow
from app.market.models import Bar
from app.ws.hub import hub
from app.ws.messages import BarMessage, QuoteMessage, ServerMessage

log = logging.getLogger(__name__)

MINUTE = timedelta(minutes=1)
QUOTE_CURRENCY = "USDT"
BACKFILL_BARS = 1000  # Binance's page size: about 16 hours of minutes
MAX_BACKOFF = 60.0

CRYPTO_ASSETS_SQL = """
SELECT a.id, a.symbol FROM asset a JOIN exchange e ON e.id = a.exchange_id
WHERE e.code = 'BINANCE' AND a.is_active ORDER BY a.id
"""

SESSIONS_FOR_ASSET_SQL = """
SELECT s.id FROM sim_session s JOIN session_asset sa ON sa.session_id = s.id
WHERE s.mode = 'live' AND s.status = 'running' AND sa.asset_id = %s ORDER BY s.id
"""

# Live sessions with an order waiting on this asset: their clock moves to now so the quote can fill it.
WAITING_SESSIONS_SQL = """
SELECT DISTINCT p.session_id FROM trade_order o JOIN portfolio p ON p.id = o.portfolio_id
JOIN sim_session s ON s.id = p.session_id
WHERE o.status = 'pending' AND o.asset_id = %s AND s.mode = 'live' AND s.status = 'running'
ORDER BY p.session_id
"""


def crypto_assets(conn: psycopg.Connection) -> dict[str, int]:
    """Binance pair (BTCUSDT) -> asset id."""
    return {r["symbol"] + QUOTE_CURRENCY: r["id"] for r in conn.execute(CRYPTO_ASSETS_SQL).fetchall()}


def stream_url(base_url: str, pairs: list[str]) -> str:
    names = [f"{p.lower()}@{kind}" for p in pairs for kind in ("miniTicker", "kline_1m")]
    return f"{base_url}/stream?streams={'/'.join(names)}"


def _ms(value: int) -> datetime:
    return datetime.fromtimestamp(value / 1000, tz=timezone.utc)


def _price(value) -> Decimal | None:
    try:
        price = Decimal(str(value)).quantize(Decimal("0.0001"))
    except (InvalidOperation, TypeError):
        return None
    return price if price > 0 else None


def store_quote(conn: psycopg.Connection, asset_id: int, data: dict, now: datetime) -> QuoteMessage | None:
    price, open_24h = _price(data.get("c")), _price(data.get("o"))
    if price is None or open_24h is None:
        return None
    # The receive time, not Binance's event time: the session clocks run on this machine's clock.
    conn.execute(
        "INSERT INTO live_quote (asset_id, price, open_24h, quoted_at) VALUES (%s, %s, %s, %s) "
        "ON CONFLICT (asset_id) DO UPDATE SET price = EXCLUDED.price, open_24h = EXCLUDED.open_24h, "
        "quoted_at = EXCLUDED.quoted_at", (asset_id, price, open_24h, now))
    return QuoteMessage(asset_id=asset_id, price=price, open_24h=open_24h, quoted_at=now)


def store_kline(conn: psycopg.Connection, asset_id: int, k: dict) -> Bar | None:
    """A closed minute, or None for one still forming (or malformed)."""
    if not k.get("x"):
        return None
    o, h, l, c = (_price(k.get(f)) for f in ("o", "h", "l", "c"))
    if None in (o, h, l, c) or l > min(o, c) or h < max(o, c):
        return None
    start = _ms(k["t"])
    # Volume in dollars (the quote currency), whole: price_bar.volume is an integer column.
    volume = int(Decimal(str(k.get("q", "0"))))
    row = conn.execute(
        "INSERT INTO price_bar (asset_id, timeframe, bar_start, bar_end, open, high, low, close, volume) "
        "VALUES (%s, '1m', %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (asset_id, timeframe, bar_start) DO NOTHING "
        "RETURNING *", (asset_id, start, start + MINUTE, o, h, l, c, volume)).fetchone()
    return Bar.model_validate(row) if row else None


def handle_message(conn: psycopg.Connection, assets: dict[str, int], message: dict,
                   now: datetime | None = None) -> list[tuple[int, ServerMessage]]:
    """Store one combined-stream message; return what each running live session should be sent."""
    now = now or utcnow()
    data = message.get("data") or {}
    asset_id = assets.get(str(data.get("s", "")).upper())
    if asset_id is None:
        return []
    out: list[tuple[int, ServerMessage]] = []
    with conn.transaction():
        if data.get("e") == "24hrMiniTicker":
            quote = store_quote(conn, asset_id, data, now)
            if quote is None:
                return []
            for r in conn.execute(SESSIONS_FOR_ASSET_SQL, (asset_id,)).fetchall():
                out.append((r["id"], quote))
            waiting = [r["session_id"] for r in conn.execute(WAITING_SESSIONS_SQL, (asset_id,)).fetchall()]
        elif data.get("e") == "kline":
            bar = store_kline(conn, asset_id, data.get("k") or {})
            if bar is None:
                return []
            for r in conn.execute(SESSIONS_FOR_ASSET_SQL, (asset_id,)).fetchall():
                out.append((r["id"], BarMessage(asset_id=asset_id, bar=bar)))
            waiting = []
        else:
            return []
    for session_id in waiting:
        with conn.transaction():
            out += [(session_id, m) for m in advance_live(conn, session_id, now)]
    return out


def backfill(conn: psycopg.Connection, client: httpx.Client, assets: dict[str, int]) -> int:
    """The last ~16 hours of closed minutes for every coin, so a chart never starts empty."""
    stored = 0
    for pair, asset_id in assets.items():
        try:
            response = client.get("/api/v3/klines", params={"symbol": pair, "interval": "1m", "limit": BACKFILL_BARS})
            response.raise_for_status()
        except httpx.HTTPError as exc:
            log.warning("crypto backfill %s failed: %s", pair, exc)
            continue
        now_ms = utcnow().timestamp() * 1000
        with conn.transaction():
            for row in response.json():
                # [open time, open, high, low, close, volume, close time, quote volume, ...]
                if row[6] >= now_ms:
                    continue  # still forming
                k = {"t": row[0], "o": row[1], "h": row[2], "l": row[3], "c": row[4], "q": row[7], "x": True}
                stored += store_kline(conn, asset_id, k) is not None
    return stored


def _ws_connect(url: str):
    from websockets.asyncio.client import connect as ws_connect

    return ws_connect(url, open_timeout=15, ping_interval=20)


@dataclass
class CryptoState:
    connected: bool = False
    last_message_at: datetime | None = None
    error: str | None = None
    pairs: list[str] = field(default_factory=list)


class CryptoFeed:
    def __init__(self, settings: Settings | None = None, connector=_ws_connect, publish=hub.publish,
                 sleep=asyncio.sleep) -> None:
        self._settings = settings
        self._connect, self._publish, self._sleep = connector, publish, sleep
        self._task: asyncio.Task | None = None
        self.state = CryptoState()

    @property
    def settings(self) -> Settings:
        return self._settings or get_settings()

    def attach(self, loop: asyncio.AbstractEventLoop) -> None:
        if self.settings.crypto_enabled:
            self._task = loop.create_task(self._run())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None

    def _backfill(self) -> dict[str, int]:
        with connect() as conn, httpx.Client(base_url=self.settings.binance_rest_url, timeout=15) as client:
            conn.autocommit = True  # each transaction() block commits on its own
            assets = crypto_assets(conn)
            stored = backfill(conn, client, assets)
            log.info("crypto backfill stored %s bars", stored)
            return assets

    async def _run(self) -> None:
        attempt = 0
        while True:
            try:
                assets = await asyncio.to_thread(self._backfill)
                if assets:
                    await self._stream(assets)
                    attempt = 0
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.state.error = f"{type(exc).__name__}: {exc}"[:300]
                log.warning("crypto feed: %s", self.state.error)
            self.state.connected = False
            await self._sleep(min(2 ** attempt, MAX_BACKOFF))
            attempt += 1

    async def _stream(self, assets: dict[str, int]) -> None:
        import json

        with connect() as conn:
            conn.autocommit = True
            async with self._connect(stream_url(self.settings.binance_stream_url, list(assets))) as ws:
                self.state.connected, self.state.error, self.state.pairs = True, None, sorted(assets)
                async for raw in ws:
                    self.state.last_message_at = utcnow()
                    out = await asyncio.to_thread(handle_message, conn, assets, json.loads(raw))
                    for session_id, msg in out:
                        self._publish(session_id, msg)


crypto_feed = CryptoFeed()
