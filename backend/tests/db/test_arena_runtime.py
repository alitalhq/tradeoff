from datetime import datetime, timedelta, timezone
from decimal import Decimal

import psycopg
import pytest

from tests.factories import (add_competition_asset, add_competitor, add_session_asset, buy, make_agent, make_asset,
                             make_competition, make_credential, make_model, make_session, make_user, record_equity)

T0 = datetime(2019, 1, 7, tzinfo=timezone.utc)
DAY = timedelta(days=1)


@pytest.fixture
def arena(db):
    owner = make_user(db)
    session = make_session(db, owner, T0, initial_cash=100)
    competition = make_competition(db, owner, session)
    agent_owner = make_user(db)
    agent = make_agent(db, agent_owner, make_model(db), make_credential(db, agent_owner))
    competitor = add_competitor(db, competition, session, agent_id=agent)
    return {"owner": owner, "session": session, "competition": competition, "agent": agent,
            "agent_owner": agent_owner, "competitor": competitor}


def decision(db, competitor_id, at):
    db.execute(
        "INSERT INTO agent_decision (competitor_id, sim_time, context_hash, context_max_ts, error) "
        "VALUES (%s, %s, '\\x00', %s, 'timeout')",
        (competitor_id, at, at),
    )


def standing(db, competition_id):
    return db.execute(
        "SELECT * FROM competition_standing WHERE competition_id = %s ORDER BY competitor_id", (competition_id,)
    ).fetchall()


def test_one_decision_per_competitor_per_instant(db, arena):
    decision(db, arena["competitor"], T0)
    with pytest.raises(psycopg.errors.UniqueViolation), db.transaction():
        decision(db, arena["competitor"], T0)


def test_decision_error_is_stored(db, arena):
    decision(db, arena["competitor"], T0)
    row = db.execute("SELECT error FROM agent_decision WHERE competitor_id = %s", (arena["competitor"],)).fetchone()
    assert row["error"] == "timeout"


def test_equity_must_match_clock(db, arena):
    with pytest.raises(psycopg.errors.RaiseException, match="equity_time_mismatch"), db.transaction():
        db.execute("INSERT INTO competitor_equity (competitor_id, sim_time, equity) VALUES (%s, %s, 100)",
                   (arena["competitor"], T0 + DAY))


def test_competition_asset_must_be_in_session(db, arena):
    inside, outside = make_asset(db), make_asset(db)
    add_session_asset(db, arena["session"], inside)
    add_competition_asset(db, arena["competition"], inside, "TKR_01")
    with pytest.raises(psycopg.errors.RaiseException, match="competition_asset_not_in_session"), db.transaction():
        add_competition_asset(db, arena["competition"], outside, "TKR_02")


def test_standing_return_and_drawdown(db, arena):
    for i, equity in enumerate([100, 120, 90]):
        record_equity(db, arena["competitor"], T0 + i * DAY, equity)
    row = standing(db, arena["competition"])[0]
    assert row["equity"] == Decimal("90.00")
    assert row["return_pct"] == Decimal("-10.00")
    assert row["max_drawdown_pct"] == Decimal("25.00")
    assert row["agent_id"] == arena["agent"] and row["owner_user_id"] == arena["agent_owner"]


def test_standing_without_snapshots_uses_initial_cash(db, arena):
    row = standing(db, arena["competition"])[0]
    assert row["equity"] == Decimal("100.00") and row["return_pct"] == Decimal("0.00")
    assert row["max_drawdown_pct"] == Decimal("0.00") and row["trade_count"] == 0


def test_standing_counts_trades_and_humans(db, arena):
    human = add_competitor(db, arena["competition"], arena["session"], user_id=arena["owner"])
    pf = db.execute("SELECT portfolio_id FROM competitor WHERE id = %s", (human,)).fetchone()["portfolio_id"]
    buy(db, pf, make_asset(db), 1, 10, T0)
    rows = {r["competitor_id"]: r for r in standing(db, arena["competition"])}
    assert rows[human]["agent_id"] is None and rows[human]["owner_user_id"] == arena["owner"]
    assert rows[human]["trade_count"] == 1


def test_disabled_at_sim_column(db, arena):
    db.execute("UPDATE competitor SET disabled_at_sim = %s WHERE id = %s", (T0, arena["competitor"]))
