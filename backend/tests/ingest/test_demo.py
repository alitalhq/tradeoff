from datetime import datetime, time
from decimal import Decimal

from app.ingest.demo import COMPANIES, NY, SPLIT, build_demo, seed_demo
from app.ingest.store import Counts
from app.replay.engine import advance
from app.trading.orders import place_order
from tests.factories import make_portfolio, make_user


def test_demo_is_deterministic():
    first, second = build_demo(), build_demo()
    assert first[0][:50] == second[0][:50] and first[1] == second[1] and first[2] == second[2]


def test_daily_bar_matches_its_hours():
    bars, _, _ = build_demo()
    day = [b for b in bars if b.symbol == "BETA" and b.start.date() == datetime(2024, 5, 6).date()]
    hours = [b for b in day if b.timeframe == "1h"]
    daily = next(b for b in day if b.timeframe == "1d")
    assert daily.open == hours[0].open and daily.close == hours[-1].close
    assert daily.high == max(b.high for b in hours) and daily.low == min(b.low for b in hours)
    assert daily.end == datetime.combine(daily.start.date(), time(16), NY)


def test_seed_is_idempotent(db):
    counts = Counts()
    seed_demo(db, counts)
    assert counts.skipped == 0
    assets = db.execute("SELECT count(*) AS n FROM asset a JOIN exchange e ON e.id = a.exchange_id "
                        "WHERE e.code = 'DEMO'").fetchone()["n"]
    assert assets == len(COMPANIES)

    again = Counts()
    seed_demo(db, again)
    assert again.inserted == 0
    assert set(again.reasons) == {"asset_exists", "duplicate"}


def test_replay_applies_demo_split(db):
    seed_demo(db, Counts())
    symbol, split_day, ratio = SPLIT
    asset = db.execute("SELECT id FROM asset WHERE symbol = %s", (symbol,)).fetchone()["id"]
    user = make_user(db)
    start = datetime(2025, 5, 28, 16, 0, tzinfo=NY)
    session = db.execute(
        "INSERT INTO sim_session (owner_user_id, mode, bar_timeframe, start_at, end_at, sim_time, status, "
        "initial_cash) VALUES (%s, 'replay', '1d', %s, %s, %s, 'running', 100000) RETURNING id",
        (user, start, datetime(2025, 6, 30, tzinfo=NY), start),
    ).fetchone()["id"]
    portfolio = make_portfolio(db, session, user)
    db.execute("INSERT INTO session_asset (session_id, asset_id) VALUES (%s, %s)", (session, asset))
    place_order(db, portfolio, asset, "buy", Decimal(10))

    while db.execute("SELECT sim_time FROM sim_session WHERE id = %s", (session,)).fetchone()["sim_time"] \
            < datetime.combine(split_day, time(16), NY):
        advance(db, session)

    qty = db.execute("SELECT net_qty FROM position WHERE portfolio_id = %s", (portfolio,)).fetchone()["net_qty"]
    assert qty == 10 * ratio
