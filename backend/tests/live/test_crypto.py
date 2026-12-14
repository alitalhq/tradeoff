import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import httpx
import psycopg
import pytest

from app.live.crypto import backfill, crypto_assets, handle_message, stream_url
from app.trading.orders import place_order
from tests.factories import make_portfolio, make_user, seed_crypto

T = datetime(2026, 12, 14, 15, 0, 20, tzinfo=timezone.utc)
SEC = timedelta(seconds=1)


@pytest.fixture
def s(db):
    coins = seed_crypto(db)
    user = make_user(db)
    session = db.execute(
        "INSERT INTO sim_session (owner_user_id, mode, bar_timeframe, start_at, sim_time, status, initial_cash, "
        "is_main) VALUES (%s, 'live', '1m', %s, %s, 'running', 10000, true) RETURNING id", (user, T, T)).fetchone()["id"]
    portfolio = make_portfolio(db, session, user)
    db.execute("INSERT INTO session_asset (session_id, asset_id) SELECT %s, unnest(%s::bigint[])",
               (session, list(coins.values())))
    return {"session": session, "portfolio": portfolio, "btc": coins["BTC"], "user": user,
            "assets": crypto_assets(db)}


def ticker(price, open_24h=100, pair="BTCUSDT"):
    return {"stream": f"{pair.lower()}@miniTicker",
            "data": {"e": "24hrMiniTicker", "E": 0, "s": pair, "c": str(price), "o": str(open_24h)}}


def kline(start: datetime, closed=True, o=100, h=101, l=99, c=100.5, pair="BTCUSDT"):
    ms = int(start.timestamp() * 1000)
    return {"stream": f"{pair.lower()}@kline_1m",
            "data": {"e": "kline", "s": pair, "k": {"t": ms, "T": ms + 59_999, "o": str(o), "h": str(h), "l": str(l),
                                                     "c": str(c), "q": "123456.78", "x": closed}}}


def status_of(db, order):
    return db.execute("SELECT status FROM trade_order WHERE id = %s", (order,)).fetchone()["status"]


def test_stream_url_asks_for_ticker_and_minute_klines():
    assert stream_url("wss://x", ["BTCUSDT"]) == "wss://x/stream?streams=btcusdt@miniTicker/btcusdt@kline_1m"


def test_quote_is_stored_and_sent_to_live_sessions_holding_the_coin(db, s):
    out = handle_message(db, s["assets"], ticker("46610.28"), now=T)
    assert [(sid, m.type, m.price) for sid, m in out] == [(s["session"], "quote", Decimal("46610.2800"))]
    q = db.execute("SELECT price, open_24h, quoted_at FROM live_quote WHERE asset_id = %s", (s["btc"],)).fetchone()
    assert (q["price"], q["open_24h"], q["quoted_at"]) == (Decimal("46610.2800"), Decimal("100.0000"), T)


def test_an_older_quote_never_overwrites_a_newer_one(db, s):
    handle_message(db, s["assets"], ticker(200), now=T)
    handle_message(db, s["assets"], ticker(150), now=T - SEC)
    assert db.execute("SELECT price FROM live_quote WHERE asset_id = %s", (s["btc"],)).fetchone()["price"] == 200


def test_unknown_pairs_and_bad_prices_are_ignored(db, s):
    assert handle_message(db, s["assets"], ticker(10, pair="FOOUSDT"), now=T) == []
    assert handle_message(db, s["assets"], ticker(0), now=T) == []
    assert handle_message(db, s["assets"], {"data": {"e": "trade", "s": "BTCUSDT"}}, now=T) == []


def test_market_order_fills_at_the_first_quote_after_it(db, s):
    handle_message(db, s["assets"], ticker(100), now=T)  # before the order: never its price
    order = place_order(db, s["portfolio"], s["btc"], "buy", Decimal("0.5"))
    out = handle_message(db, s["assets"], ticker(101), now=T + 2 * SEC)
    fills = [m for _, m in out if m.type == "fill"]
    assert [(f.order_id, f.status, f.price) for f in fills] == [(order, "filled", Decimal("101.0000"))]
    fill = db.execute("SELECT price, filled_at_sim FROM fill WHERE order_id = %s", (order,)).fetchone()
    assert (fill["price"], fill["filled_at_sim"]) == (Decimal("101.0000"), T + 2 * SEC)
    cash = db.execute("SELECT cash FROM portfolio WHERE id = %s", (s["portfolio"],)).fetchone()["cash"]
    assert cash == Decimal("9949.50")


def test_a_quote_older_than_the_order_does_not_fill_it(db, s):
    db.execute("UPDATE sim_session SET sim_time = %s WHERE id = %s", (T + 5 * SEC, s["session"]))
    order = place_order(db, s["portfolio"], s["btc"], "buy", Decimal(1))
    handle_message(db, s["assets"], ticker(100), now=T + SEC)  # arrived late, stamped before the order
    assert status_of(db, order) == "pending"


def test_limit_buy_waits_for_its_price(db, s):
    order = place_order(db, s["portfolio"], s["btc"], "buy", Decimal(1), "limit", Decimal(95))
    handle_message(db, s["assets"], ticker(100), now=T + SEC)
    assert status_of(db, order) == "pending"
    handle_message(db, s["assets"], ticker(94), now=T + 2 * SEC)
    assert status_of(db, order) == "filled"
    assert db.execute("SELECT price FROM fill WHERE order_id = %s", (order,)).fetchone()["price"] == 94


def test_buy_beyond_cash_is_rejected(db, s):
    order = place_order(db, s["portfolio"], s["btc"], "buy", Decimal(1))
    handle_message(db, s["assets"], ticker(20000), now=T + SEC)
    assert db.execute("SELECT status, reject_reason FROM trade_order WHERE id = %s", (order,)).fetchone() == \
        {"status": "rejected", "reject_reason": "insufficient_cash"}


def test_positions_are_valued_at_the_quote_the_clock_has_reached(db, s):
    handle_message(db, s["assets"], ticker(123), now=T)
    price = lambda: db.execute("SELECT latest_price_as_of(%s, %s) AS p", (s["session"], s["btc"])).fetchone()["p"]
    assert price() == 123
    handle_message(db, s["assets"], ticker(130), now=T + 10 * SEC)  # the clock is still at T
    assert price() is None or price() != 130


def test_only_closed_klines_are_stored_and_pushed(db, s):
    start = T.replace(second=0)
    assert handle_message(db, s["assets"], kline(start, closed=False), now=T) == []
    out = handle_message(db, s["assets"], kline(start), now=T)
    assert [(sid, m.type, m.bar.bar_end) for sid, m in out] == [(s["session"], "bar", start + timedelta(minutes=1))]
    row = db.execute("SELECT close, volume FROM price_bar WHERE asset_id = %s AND timeframe = '1m'",
                     (s["btc"],)).fetchone()
    assert (row["close"], row["volume"]) == (Decimal("100.5000"), 123456)
    assert handle_message(db, s["assets"], kline(start), now=T) == []  # a repeat stores nothing


def test_inconsistent_kline_is_dropped(db, s):
    assert handle_message(db, s["assets"], kline(T.replace(second=0), h=99, l=98), now=T) == []


def test_backfill_skips_the_forming_minute(db, s):
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    old = now_ms - 120_000

    def reply(request):
        assert request.url.params["symbol"] in ("BTCUSDT", "ETHUSDT")
        return httpx.Response(200, json=[
            [old, "1", "2", "0.5", "1.5", "10", old + 59_999, "15.2"],
            [now_ms - 10_000, "1", "2", "0.5", "1.5", "10", now_ms + 50_000, "15.2"],
        ])

    with httpx.Client(base_url="https://binance.test", transport=httpx.MockTransport(reply)) as client:
        assert backfill(db, client, {"BTCUSDT": s["btc"]}) == 1


def test_one_open_main_account_per_user(db, s):
    with pytest.raises(psycopg.errors.UniqueViolation):
        with db.transaction():
            db.execute("INSERT INTO sim_session (owner_user_id, mode, bar_timeframe, start_at, sim_time, status, "
                       "initial_cash, is_main) VALUES (%s, 'live', '1m', %s, %s, 'running', 10000, true)",
                       (s["user"], T, T))


def test_a_replay_session_cannot_be_a_main_account(db, s):
    with pytest.raises(psycopg.errors.CheckViolation):
        with db.transaction():
            db.execute("INSERT INTO sim_session (owner_user_id, mode, bar_timeframe, start_at, end_at, sim_time, "
                       "initial_cash, is_main) VALUES (%s, 'replay', '1d', %s, %s, %s, 10000, true)",
                       (s["user"], T, T + SEC, T))
