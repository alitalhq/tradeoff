"""Alpaca real-time streams: minute bars and news for the assets of running live sessions.

Messages are stored first and only then pushed to sessions, and a bar is pushed only once the
session clock has reached its end, so a live session never shows a bar that has not closed.
"""

import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

import psycopg

from app.live.clock import advance_live, utcnow
from app.market.models import Bar, NewsItem
from app.ws.messages import BarMessage, NewsMessage, ServerMessage

MINUTE = timedelta(minutes=1)

WANTED_SQL = """
SELECT DISTINCT a.symbol FROM sim_session s
JOIN session_asset sa ON sa.session_id = s.id JOIN asset a ON a.id = sa.asset_id
WHERE s.mode = 'live' AND s.status = 'running' ORDER BY a.symbol
"""

SESSIONS_FOR_ASSETS_SQL = """
SELECT DISTINCT s.id FROM sim_session s JOIN session_asset sa ON sa.session_id = s.id
WHERE s.mode = 'live' AND s.status = 'running' AND sa.asset_id = ANY(%s) ORDER BY s.id
"""


class FeedError(Exception):
    """The provider refused us (bad keys, too many symbols, plan limits)."""


@dataclass(frozen=True)
class Stream:
    name: str  # "bars" | "news"
    url: str


def streams(base_url: str, feed: str) -> list[Stream]:
    return [Stream("bars", f"{base_url}/v2/{feed}"), Stream("news", f"{base_url}/v1beta1/news")]


def wanted_symbols(conn: psycopg.Connection) -> list[str]:
    return [r["symbol"] for r in conn.execute(WANTED_SQL).fetchall()]


def auth_message(key_id: str, secret: str) -> str:
    return json.dumps({"action": "auth", "key": key_id, "secret": secret})


def subscription_messages(stream: str, current: set[str], wanted: set[str]) -> list[str]:
    channel = "bars" if stream == "bars" else "news"
    out = []
    if wanted - current:
        out.append(json.dumps({"action": "subscribe", channel: sorted(wanted - current)}))
    if current - wanted:
        out.append(json.dumps({"action": "unsubscribe", channel: sorted(current - wanted)}))
    return out


def check_control(messages: list[dict]) -> str | None:
    """'connected' / 'authenticated' on success; raises on an error message."""
    for m in messages:
        if m.get("T") == "error":
            raise FeedError(f"{m.get('code')}: {m.get('msg')}")
        if m.get("T") == "success":
            return m.get("msg")
    return None


def _time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _asset_id(conn, symbol: str) -> int | None:
    row = conn.execute("SELECT id FROM asset WHERE symbol = %s", (symbol,)).fetchone()
    return row["id"] if row else None


def _sessions(conn, asset_ids: list[int]) -> list[int]:
    return [r["id"] for r in conn.execute(SESSIONS_FOR_ASSETS_SQL, (asset_ids,)).fetchall()]


def _store_bar(conn, m: dict) -> tuple[int, Bar] | None:
    asset_id = _asset_id(conn, m.get("S", ""))
    if asset_id is None:
        return None
    o, h, l, c = (Decimal(str(m[k])) for k in ("o", "h", "l", "c"))
    if min(o, h, l, c) <= 0 or l > min(o, c) or h < max(o, c):
        return None
    start = _time(m["t"])
    row = conn.execute(
        "INSERT INTO price_bar (asset_id, timeframe, bar_start, bar_end, open, high, low, close, volume) "
        "VALUES (%s, '1m', %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (asset_id, timeframe, bar_start) DO NOTHING "
        "RETURNING *", (asset_id, start, start + MINUTE, o, h, l, c, int(m.get("v", 0))),
    ).fetchone()
    return (asset_id, Bar.model_validate(row)) if row else None


def _store_news(conn, m: dict) -> tuple[list[int], NewsItem] | None:
    ids = [i for i in (_asset_id(conn, s) for s in m.get("symbols") or []) if i is not None]
    if not ids or not m.get("headline") or not m.get("url"):
        return None
    row = conn.execute(
        "INSERT INTO news (source, external_id, headline, summary, url, published_at) VALUES (%s, %s, %s, %s, %s, %s) "
        "ON CONFLICT (source, external_id) DO NOTHING RETURNING *",
        (m.get("source") or "benzinga", str(m["id"]), m["headline"].strip(), (m.get("summary") or "").strip(),
         m["url"], _time(m["created_at"])),
    ).fetchone()
    if row is None:
        return None
    conn.execute("INSERT INTO news_asset (news_id, asset_id) SELECT %s, unnest(%s::bigint[])", (row["id"], ids))
    return ids, NewsItem.model_validate(row)


def handle_messages(conn: psycopg.Connection, messages: list[dict],
                    now: datetime | None = None) -> list[tuple[int, ServerMessage]]:
    """Store stream data; return (session_id, message) pairs to publish, clock first."""
    out: list[tuple[int, ServerMessage]] = []
    for m in messages:
        kind = m.get("T")
        if kind == "error":
            raise FeedError(f"{m.get('code')}: {m.get('msg')}")
        with conn.transaction():
            if kind == "b":
                stored = _store_bar(conn, m)
                if stored is None:
                    continue
                asset_id, bar = stored
                for sid in _sessions(conn, [asset_id]):
                    clock_msgs = advance_live(conn, sid, now or utcnow())
                    out += [(sid, msg) for msg in clock_msgs]
                    clock = clock_msgs[0].sim_time if clock_msgs else None
                    if clock is not None and bar.bar_end <= clock:
                        out.append((sid, BarMessage(asset_id=asset_id, bar=bar)))
            elif kind == "n":
                stored = _store_news(conn, m)
                if stored is None:
                    continue
                asset_ids, item = stored
                for sid in _sessions(conn, asset_ids):
                    if item.published_at <= (now or utcnow()):
                        out.append((sid, NewsMessage(item=item)))
    return out
