import asyncio
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.config import Settings
from app.live.clock import advance_live, stop_live
from app.live.feed import FeedError, check_control, handle_messages, subscription_messages, wanted_symbols
from app.live.service import LiveService
from app.trading.orders import place_order
from tests.factories import add_session_asset, make_asset, make_bar, make_portfolio, make_user

T = datetime(2026, 12, 14, 15, 0, 20, tzinfo=timezone.utc)
MIN = timedelta(minutes=1)


@pytest.fixture
def s(db):
    user = make_user(db)
    session = db.execute(
        "INSERT INTO sim_session (owner_user_id, mode, bar_timeframe, start_at, sim_time, status, initial_cash) "
        "VALUES (%s, 'live', '1m', %s, %s, 'running', 10000) RETURNING id", (user, T, T)).fetchone()["id"]
    portfolio = make_portfolio(db, session, user)
    asset = make_asset(db, "LIVEA")
    add_session_asset(db, session, asset)
    return {"session": session, "portfolio": portfolio, "asset": asset}


def bar_msg(symbol="LIVEA", start=T.replace(second=0) + MIN, price=10.0):
    return {"T": "b", "S": symbol, "o": price, "h": price + 0.5, "l": price - 0.5, "c": price, "v": 300,
            "t": start.isoformat().replace("+00:00", "Z")}


def clock_of(db, session):
    return db.execute("SELECT sim_time, status FROM sim_session WHERE id = %s", (session,)).fetchone()


def test_clock_follows_now_and_fills_on_the_next_minute(db, s):
    place_order(db, s["portfolio"], s["asset"], "buy", Decimal(2))
    make_bar(db, s["asset"], T.replace(second=0), open_=9, timeframe="1m")  # started before the order
    make_bar(db, s["asset"], T.replace(second=0) + MIN, open_=10, timeframe="1m")
    msgs = advance_live(db, s["session"], T + 2 * MIN)
    assert [m.type for m in msgs] == ["clock", "fill"]
    assert msgs[1].price == Decimal("10.0000")
    assert clock_of(db, s["session"])["sim_time"] == T + 2 * MIN


def test_clock_never_moves_back(db, s):
    advance_live(db, s["session"], T + MIN)
    advance_live(db, s["session"], T)
    assert clock_of(db, s["session"])["sim_time"] == T + MIN


def test_stop_cancels_pending_orders(db, s):
    order = place_order(db, s["portfolio"], s["asset"], "buy", Decimal(1))
    stop_live(db, s["session"], T + MIN)
    assert clock_of(db, s["session"])["status"] == "finished"
    assert db.execute("SELECT status FROM trade_order WHERE id = %s", (order,)).fetchone()["status"] == "cancelled"
    assert advance_live(db, s["session"], T + 5 * MIN) == []


def test_bar_stored_and_pushed_after_the_clock(db, s):
    out = handle_messages(db, [bar_msg()], now=T + 2 * MIN)
    assert [(sid, m.type) for sid, m in out] == [(s["session"], "clock"), (s["session"], "bar")]
    assert db.execute("SELECT count(*) AS n FROM price_bar WHERE asset_id = %s AND timeframe = '1m'",
                      (s["asset"],)).fetchone()["n"] == 1
    # A duplicate delivery is stored once and pushed once.
    assert handle_messages(db, [bar_msg()], now=T + 2 * MIN) == []


def test_unclosed_bar_not_pushed(db, s):
    out = handle_messages(db, [bar_msg(start=T + MIN)], now=T + MIN)
    assert [m.type for _, m in out] == ["clock"]


def test_unknown_symbol_and_bad_bar_ignored(db, s):
    bad = bar_msg()
    bad["l"] = 20
    assert handle_messages(db, [bar_msg(symbol="NOPE"), bad], now=T + 5 * MIN) == []


def test_news_stored_linked_and_pushed(db, s):
    news = {"T": "n", "id": 77, "headline": "Live headline", "summary": "", "url": "https://n",
            "created_at": T.isoformat(), "symbols": ["LIVEA", "OTHER"], "source": "benzinga"}
    out = handle_messages(db, [news], now=T + MIN)
    assert [(sid, m.type) for sid, m in out] == [(s["session"], "news")]
    assert db.execute("SELECT count(*) AS n FROM news_asset na JOIN news n ON n.id = na.news_id "
                      "WHERE n.external_id = '77'").fetchone()["n"] == 1


def test_provider_error_raises(db):
    with pytest.raises(FeedError, match="406"):
        handle_messages(db, [{"T": "error", "code": 406, "msg": "connection limit exceeded"}])
    with pytest.raises(FeedError):
        check_control([{"T": "error", "code": 402, "msg": "auth failed"}])
    assert check_control([{"T": "success", "msg": "authenticated"}]) == "authenticated"


def test_wanted_symbols_are_running_live_sessions_only(db, s):
    assert wanted_symbols(db) == ["LIVEA"]
    stop_live(db, s["session"], T + MIN)
    assert wanted_symbols(db) == []


def test_subscription_diff():
    msgs = [json.loads(m) for m in subscription_messages("bars", {"A", "B"}, {"B", "C"})]
    assert msgs == [{"action": "subscribe", "bars": ["C"]}, {"action": "unsubscribe", "bars": ["A"]}]
    assert subscription_messages("news", {"A"}, {"A"}) == []


class FakeSocket:
    def __init__(self, incoming):
        self.incoming = list(incoming)
        self.sent = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def recv(self):
        if not self.incoming:
            raise ConnectionError("closed")
        return json.dumps(self.incoming.pop(0))

    async def send(self, text):
        self.sent.append(json.loads(text))


def test_stream_authenticates_subscribes_and_publishes():
    socket = FakeSocket([[{"T": "success", "msg": "connected"}], [{"T": "success", "msg": "authenticated"}],
                         [{"T": "subscription", "bars": ["LIVEA"]}], [bar_msg()]])
    published, handled = [], []
    service = LiveService(settings=Settings(alpaca_api_key_id="kid", alpaca_api_secret_key="secret-value-123"),
                          connector=lambda url: socket, wanted=lambda: ["LIVEA"],
                          handle=lambda msgs: handled.append(msgs) or [(1, "msg")],
                          publish=lambda sid, msg: published.append((sid, msg)))

    async def run():
        service._wake["bars"] = asyncio.Event()
        service.state["bars"] = state = type("S", (), {})()
        with pytest.raises(ConnectionError):
            await service._session(type("Stream", (), {"name": "bars", "url": "wss://x"})(), state)
        return state

    state = asyncio.run(run())
    assert socket.sent == [{"action": "auth", "key": "kid", "secret": "secret-value-123"},
                           {"action": "subscribe", "bars": ["LIVEA"]}]
    assert published == [(1, "msg"), (1, "msg")]
    assert len(handled) == 2 and state.symbols == ["LIVEA"]


def test_stream_rejects_bad_keys():
    socket = FakeSocket([[{"T": "success", "msg": "connected"}], [{"T": "error", "code": 402, "msg": "auth failed"}]])
    service = LiveService(settings=Settings(alpaca_api_key_id="kid", alpaca_api_secret_key="secret"),
                          connector=lambda url: socket, wanted=lambda: ["A"])

    async def run():
        service._wake["bars"] = asyncio.Event()
        await service._session(type("Stream", (), {"name": "bars", "url": "wss://x"})(), type("S", (), {})())

    with pytest.raises(FeedError, match="402"):
        asyncio.run(run())
