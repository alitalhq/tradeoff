"""The main account: one live crypto session per user, opened on first use with the starting cash."""

import psycopg
from fastapi import APIRouter, BackgroundTasks, Depends

from app.api.deps import Conn
from app.api.schemas import LeaderboardRow, QuoteOut, SessionOut
from app.api.sessions import load_session
from app.auth.deps import get_current_user
from app.live.clock import stop_live, utcnow
from app.ws.hub import hub
from app.ws.messages import ClockMessage

router = APIRouter(tags=["account"])

STARTING_CASH = 10_000

OPEN_MAIN_SQL = """
SELECT id FROM sim_session WHERE owner_user_id = %s AND is_main AND status <> 'finished'
"""

QUOTES_SQL = """
SELECT a.id AS asset_id, a.symbol, a.name, q.price, q.open_24h, q.quoted_at
FROM asset a JOIN exchange e ON e.id = a.exchange_id
LEFT JOIN live_quote q ON q.asset_id = a.id
WHERE e.code = 'BINANCE' AND a.is_active
ORDER BY a.id
"""


def open_main_account(conn: psycopg.Connection, user_id: int) -> int:
    """The user's open main account, created if there is none. Safe against two tabs racing."""
    row = conn.execute(OPEN_MAIN_SQL, (user_id,)).fetchone()
    if row:
        return row["id"]
    now = utcnow()
    try:
        with conn.transaction():
            session_id = conn.execute(
                "INSERT INTO sim_session (owner_user_id, mode, bar_timeframe, start_at, end_at, sim_time, status, "
                "initial_cash, is_main) VALUES (%s, 'live', '1m', %s, NULL, %s, 'running', %s, true) RETURNING id",
                (user_id, now, now, STARTING_CASH),
            ).fetchone()["id"]
            conn.execute("INSERT INTO portfolio (session_id, user_id) VALUES (%s, %s)", (session_id, user_id))
            conn.execute(
                "INSERT INTO session_asset (session_id, asset_id) SELECT %s, a.id FROM asset a "
                "JOIN exchange e ON e.id = a.exchange_id WHERE e.code = 'BINANCE' AND a.is_active",
                (session_id,),
            )
    except psycopg.errors.UniqueViolation:
        # Another request opened it first (sim_session_one_open_main).
        return conn.execute(OPEN_MAIN_SQL, (user_id,)).fetchone()["id"]
    return session_id


@router.get("/account", response_model=SessionOut)
def get_account(*, user_id: int = Depends(get_current_user), conn: Conn):
    return load_session(conn, open_main_account(conn, user_id), user_id)


@router.post("/account/reset", response_model=SessionOut)
def reset_account(*, background: BackgroundTasks, user_id: int = Depends(get_current_user), conn: Conn):
    """Close the current account (kept for the record) and open a new one with the starting cash."""
    old = conn.execute(OPEN_MAIN_SQL + " FOR UPDATE", (user_id,)).fetchone()
    if old:
        end = stop_live(conn, old["id"], utcnow())
        background.add_task(hub.publish, old["id"], ClockMessage(sim_time=end, status="finished"))
    return load_session(conn, open_main_account(conn, user_id), user_id)


@router.get("/market/quotes", response_model=list[QuoteOut])
def quotes(*, user_id: int = Depends(get_current_user), conn: Conn):
    return conn.execute(QUOTES_SQL).fetchall()


@router.get("/leaderboard", response_model=list[LeaderboardRow])
def leaderboard(*, user_id: int = Depends(get_current_user), conn: Conn):
    """Everyone's open main account, best first. Shows display names only."""
    return conn.execute(
        "SELECT rank() OVER (ORDER BY equity DESC) AS rank, display_name, round(equity, 2) AS equity, "
        "round((equity / initial_cash - 1) * 100, 2) AS return_pct, user_id = %s AS is_me "
        "FROM account_leaderboard ORDER BY equity DESC, session_id LIMIT 50", (user_id,)).fetchall()
