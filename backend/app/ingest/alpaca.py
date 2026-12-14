"""Alpaca REST client for the asset list, bars, news (Benzinga) and corporate actions.

Only the fields the database stores are kept. Keys travel in headers and never appear in errors.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import httpx

from app.arena.crypto import redact
from app.config import Settings, get_settings

NEW_YORK = ZoneInfo("America/New_York")
# Regular session open: splits and ex-dividend dates take effect before the first trade of the day.
MARKET_OPEN = time(9, 30)
# Daily bars can include extended-hours trades, so a day's bar becomes visible only when those end.
EXTENDED_CLOSE = time(20, 0)

TIMEFRAMES = {"1m": ("1Min", timedelta(minutes=1)), "1h": ("1Hour", timedelta(hours=1)),
              "1d": ("1Day", timedelta(days=1))}
BAR_PAGE = 10000
NEWS_PAGE = 50
ACTION_PAGE = 1000
SYMBOLS_PER_REQUEST = 100


class AlpacaError(Exception):
    """A failed Alpaca request. The message never contains the API keys."""


@dataclass(frozen=True)
class AssetRow:
    symbol: str
    name: str
    exchange: str
    active: bool


@dataclass(frozen=True)
class BarRow:
    symbol: str
    timeframe: str
    start: datetime
    end: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int


@dataclass(frozen=True)
class NewsRow:
    source: str
    external_id: str
    headline: str
    summary: str
    url: str
    published_at: datetime
    symbols: tuple[str, ...]


@dataclass(frozen=True)
class ActionRow:
    symbol: str
    action_type: str  # split | dividend
    effective_at: datetime
    ratio: Decimal | None
    amount: Decimal | None


def _parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _market_open(day: str) -> datetime:
    return datetime.combine(date.fromisoformat(day), MARKET_OPEN, NEW_YORK)


def _bar_span(at: datetime, timeframe: str, length: timedelta) -> tuple[datetime, datetime]:
    """Alpaca stamps a daily bar at midnight New York time; it covers that day's trading."""
    if timeframe != "1d":
        return at, at + length
    day = at.astimezone(NEW_YORK).date()
    return datetime.combine(day, MARKET_OPEN, NEW_YORK), datetime.combine(day, EXTENDED_CLOSE, NEW_YORK)


def _chunks(items: list[str], size: int) -> Iterator[list[str]]:
    for i in range(0, len(items), size):
        yield items[i:i + size]


class AlpacaClient:
    def __init__(self, settings: Settings | None = None, http: httpx.Client | None = None) -> None:
        self.settings = settings or get_settings()
        if not self.settings.alpaca_configured:
            raise AlpacaError("alpaca_not_configured: set ALPACA_API_KEY_ID and ALPACA_API_SECRET_KEY")
        self._http = http or httpx.Client(timeout=30)
        self._headers = {"APCA-API-KEY-ID": self.settings.alpaca_api_key_id,
                         "APCA-API-SECRET-KEY": self.settings.alpaca_api_secret_key}

    def close(self) -> None:
        self._http.close()

    def _get(self, url: str, params: dict) -> dict | list:
        secret = self.settings.alpaca_api_secret_key
        try:
            response = self._http.get(url, params=params, headers=self._headers)
        except httpx.HTTPError as exc:
            raise AlpacaError(redact(f"connection_error: {type(exc).__name__}", secret)) from exc
        if response.status_code >= 400:
            raise AlpacaError(redact(f"http_{response.status_code}: {response.text[:300]}", secret))
        return response.json()

    def _pages(self, url: str, params: dict) -> Iterator[dict]:
        token = None
        while True:
            page = self._get(url, {**params, **({"page_token": token} if token else {})})
            yield page
            token = page.get("next_page_token")
            if not token:
                return

    def assets(self) -> list[AssetRow]:
        rows = self._get(f"{self.settings.alpaca_trading_url}/v2/assets",
                         {"status": "active", "asset_class": "us_equity"})
        return [AssetRow(a["symbol"], (a.get("name") or a["symbol"]).strip()[:200], a.get("exchange") or "OTC",
                         a.get("status") == "active" and bool(a.get("tradable")))
                for a in rows]

    def bars(self, symbols: list[str], timeframe: str, start: datetime, end: datetime) -> Iterator[BarRow]:
        """Raw (unadjusted) bars: splits and dividends are applied by the replay from corporate_action."""
        code, length = TIMEFRAMES[timeframe]
        for chunk in _chunks(symbols, SYMBOLS_PER_REQUEST):
            params = {"symbols": ",".join(chunk), "timeframe": code, "start": start.isoformat(),
                      "end": end.isoformat(), "limit": BAR_PAGE, "adjustment": "raw",
                      "feed": self.settings.alpaca_feed, "sort": "asc"}
            for page in self._pages(f"{self.settings.alpaca_data_url}/v2/stocks/bars", params):
                for symbol, bars in (page.get("bars") or {}).items():
                    for b in bars:
                        begin, finish = _bar_span(_parse_time(b["t"]), timeframe, length)
                        yield BarRow(symbol, timeframe, begin, finish, Decimal(str(b["o"])),
                                     Decimal(str(b["h"])), Decimal(str(b["l"])), Decimal(str(b["c"])),
                                     int(b["v"]))

    def news(self, symbols: list[str], start: datetime, end: datetime) -> Iterator[NewsRow]:
        for chunk in _chunks(symbols, SYMBOLS_PER_REQUEST):
            params = {"symbols": ",".join(chunk), "start": start.isoformat(), "end": end.isoformat(),
                      "limit": NEWS_PAGE, "sort": "asc", "include_content": "false"}
            for page in self._pages(f"{self.settings.alpaca_data_url}/v1beta1/news", params):
                for n in page.get("news") or []:
                    # created_at is the first publication; updated_at would date a revision later.
                    yield NewsRow(n.get("source") or "benzinga", str(n["id"]), (n.get("headline") or "").strip(),
                                  (n.get("summary") or "").strip(), n.get("url") or "",
                                  _parse_time(n["created_at"]), tuple(n.get("symbols") or ()))

    def corporate_actions(self, symbols: list[str], start: date, end: date) -> Iterator[ActionRow]:
        for chunk in _chunks(symbols, SYMBOLS_PER_REQUEST):
            params = {"symbols": ",".join(chunk), "types": "forward_split,reverse_split,cash_dividend",
                      "start": start.isoformat(), "end": end.isoformat(), "limit": ACTION_PAGE}
            for page in self._pages(f"{self.settings.alpaca_data_url}/v1/corporate-actions", params):
                actions = page.get("corporate_actions") or {}
                for kind in ("forward_splits", "reverse_splits"):
                    for a in actions.get(kind) or []:
                        old, new = Decimal(str(a["old_rate"])), Decimal(str(a["new_rate"]))
                        if old > 0 and new > 0 and a.get("ex_date"):
                            yield ActionRow(a["symbol"], "split", _market_open(a["ex_date"]), new / old, None)
                for a in actions.get("cash_dividends") or []:
                    rate = Decimal(str(a["rate"]))
                    if rate > 0 and a.get("ex_date"):
                        yield ActionRow(a["symbol"], "dividend", _market_open(a["ex_date"]), None, rate)
