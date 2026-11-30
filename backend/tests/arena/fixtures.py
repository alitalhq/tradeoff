"""A small competition: two masked assets with daily bars, an agent and a human."""

from datetime import datetime, timedelta, timezone

from tests.factories import (add_competition_asset, add_competitor, add_session_asset, make_agent, make_asset,
                             make_bar, make_competition, make_credential, make_model, make_session, make_user)

START = datetime(2019, 1, 7, tzinfo=timezone.utc)
DAY = timedelta(days=1)
OPEN = timedelta(hours=14, minutes=30)
LENGTH = timedelta(hours=6, minutes=30)


def bar_end(day: int):
    return START + day * DAY + OPEN + LENGTH


def build(db, anonymized=True, days=5, with_pre_start_bar=True):
    owner = make_user(db)
    session = make_session(db, owner, START, end=START + 60 * DAY, initial_cash=1000)
    db.execute("UPDATE sim_session SET status = 'running' WHERE id = %s", (session,))
    competition = make_competition(db, owner, session, anonymized=anonymized)
    apple = make_asset(db, "AAPLX")
    db.execute("UPDATE asset SET name = 'Applex Inc' WHERE id = %s", (apple,))
    other = make_asset(db)
    for asset, mask in ((apple, "TKR_01"), (other, "TKR_02")):
        add_session_asset(db, session, asset)
        add_competition_asset(db, competition, asset, mask)
        if with_pre_start_bar:
            make_bar(db, asset, START - 3 * DAY + OPEN, 50, length=LENGTH)
        for day in range(days):
            make_bar(db, asset, START + day * DAY + OPEN, 50 + day, close=50 + day, length=LENGTH)
    agent_owner = make_user(db)
    model = make_model(db)
    agent = make_agent(db, agent_owner, model, make_credential(db, agent_owner))
    competitor = add_competitor(db, competition, session, agent_id=agent)
    human = add_competitor(db, competition, session, user_id=owner)
    portfolio = db.execute("SELECT portfolio_id FROM competitor WHERE id = %s", (competitor,)).fetchone()["portfolio_id"]
    return {"owner": owner, "session": session, "competition": competition, "apple": apple, "other": other,
            "agent": agent, "agent_owner": agent_owner, "competitor": competitor, "human": human,
            "portfolio": portfolio, "model": model}


def set_clock(db, session_id, at):
    db.execute("UPDATE sim_session SET sim_time = %s WHERE id = %s", (at, session_id))
