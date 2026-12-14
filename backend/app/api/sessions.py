from datetime import timedelta

import psycopg
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status

from app.api.deps import Conn
from app.api.schemas import PeriodLimitIn, PortfolioOut, SessionCreate, SessionOut, SessionSummary
from app.auth.deps import get_current_user
from app.config import get_settings
from app.live.backfill import backfill
from app.live.clock import utcnow
from app.live.service import live
from app.replay.runner import runner

router = APIRouter(prefix="/sessions", tags=["sessions"])

SESSION_SQL = """
SELECT s.id, s.mode, s.bar_timeframe, s.start_at, s.end_at, s.sim_time, s.speed, s.status,
       s.initial_cash, s.period_length_days, s.is_main, p.id AS portfolio_id
FROM sim_session s
JOIN portfolio p ON p.session_id = s.id AND p.user_id = s.owner_user_id
WHERE s.id = %s AND s.owner_user_id = %s
"""


def load_session(conn: psycopg.Connection, session_id: int, user_id: int) -> dict:
    """The user's own session or 404 (never 403, so session ids do not leak)."""
    row = conn.execute(SESSION_SQL, (session_id, user_id)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="session not found")
    row["periods"] = conn.execute(
        "SELECT period_no, starts_at, ends_at FROM trading_period WHERE session_id = %s ORDER BY period_no",
        (session_id,),
    ).fetchall()
    row["asset_ids"] = [r["asset_id"] for r in conn.execute(
        "SELECT asset_id FROM session_asset WHERE session_id = %s ORDER BY asset_id", (session_id,)
    ).fetchall()]
    return row


@router.get("", response_model=list[SessionSummary])
def list_sessions(*, user_id: int = Depends(get_current_user), conn: Conn):
    """The user's own sessions, newest first. Arena sessions are listed under their competition."""
    return conn.execute(
        "SELECT s.id, s.mode, s.bar_timeframe, s.start_at, s.end_at, s.sim_time, s.status, s.initial_cash, "
        "s.created_at, s.is_main, p.cash, (SELECT count(*) FROM session_asset sa WHERE sa.session_id = s.id) AS asset_count "
        "FROM sim_session s JOIN portfolio p ON p.session_id = s.id AND p.user_id = s.owner_user_id "
        "WHERE s.owner_user_id = %s AND NOT EXISTS (SELECT 1 FROM competition c WHERE c.session_id = s.id) "
        "ORDER BY s.created_at DESC, s.id DESC LIMIT 200",
        (user_id,),
    ).fetchall()


@router.post("", status_code=status.HTTP_201_CREATED, response_model=SessionOut,
             responses={409: {"description": "Live data is not configured on this server"}})
def create_session(*, body: SessionCreate, background: BackgroundTasks, user_id: int = Depends(get_current_user),
                   conn: Conn):
    if body.mode == "live" and not get_settings().alpaca_configured:
        raise HTTPException(status_code=409, detail={"reason": "live_unavailable"})
    start = body.start_at if body.mode == "replay" else utcnow()
    session_id = conn.execute(
        "INSERT INTO sim_session (owner_user_id, mode, bar_timeframe, start_at, end_at, sim_time, speed, "
        "status, initial_cash, period_length_days) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (user_id, body.mode, body.bar_timeframe, start, body.end_at, start, body.speed,
         "created" if body.mode == "replay" else "running", body.initial_cash, body.period_length_days),
    ).fetchone()["id"]
    conn.execute("INSERT INTO portfolio (session_id, user_id) VALUES (%s, %s)", (session_id, user_id))

    asset_ids = sorted(set(body.asset_ids or []))
    if asset_ids:
        known = conn.execute("SELECT count(*) AS n FROM asset WHERE id = ANY(%s)", (asset_ids,)).fetchone()["n"]
        if known != len(asset_ids):
            raise HTTPException(status_code=404, detail="asset not found")
        conn.execute(
            "INSERT INTO session_asset (session_id, asset_id) SELECT %s, unnest(%s::bigint[])",
            (session_id, asset_ids),
        )

    if body.period_length_days and body.end_at:
        # Bounded by SessionCreate validation (MAX_PERIODS); the last period is cut at end_at.
        conn.execute(
            """
            INSERT INTO trading_period (session_id, period_no, starts_at, ends_at)
            SELECT %(sid)s, n + 1, %(start)s + n * %(step)s, least(%(start)s + (n + 1) * %(step)s, %(end)s)
            FROM generate_series(0, ceil(extract(epoch FROM %(end)s - %(start)s)
                                         / extract(epoch FROM %(step)s))::int - 1) AS n
            """,
            {"sid": session_id, "start": body.start_at, "end": body.end_at,
             "step": timedelta(days=body.period_length_days)},
        )
    if body.mode == "live":
        # After the response has committed: the feed subscribes and history is fetched for the chart.
        background.add_task(live.notify)
        background.add_task(backfill, session_id)
    return load_session(conn, session_id, user_id)


@router.get("/{session_id}", response_model=SessionOut)
def get_session(*, session_id: int, user_id: int = Depends(get_current_user), conn: Conn):
    return load_session(conn, session_id, user_id)


@router.get("/{session_id}/portfolio", response_model=PortfolioOut)
def get_portfolio(*, session_id: int, user_id: int = Depends(get_current_user), conn: Conn):
    session = load_session(conn, session_id, user_id)
    cash = conn.execute("SELECT cash FROM portfolio WHERE id = %s", (session["portfolio_id"],)).fetchone()["cash"]
    positions = conn.execute(
        "SELECT pos.asset_id, a.symbol, pos.net_qty, pos.avg_cost, "
        "       latest_price_as_of(%s, pos.asset_id) AS last_price "
        "FROM position pos JOIN asset a ON a.id = pos.asset_id "
        "WHERE pos.portfolio_id = %s ORDER BY a.symbol",
        (session_id, session["portfolio_id"]),
    ).fetchall()
    return {"cash": cash, "positions": positions}


@router.put("/{session_id}/periods/{period_no}/limit", status_code=status.HTTP_204_NO_CONTENT)
def set_period_limit(*, session_id: int, period_no: int, body: PeriodLimitIn, background: BackgroundTasks,
                     user_id: int = Depends(get_current_user), conn: Conn):
    session = load_session(conn, session_id, user_id)
    period = conn.execute(
        "SELECT id, starts_at, ends_at FROM trading_period WHERE session_id = %s AND period_no = %s",
        (session_id, period_no),
    ).fetchone()
    if period is None:
        raise HTTPException(status_code=404, detail="period not found")
    if period["ends_at"] <= session["sim_time"]:
        raise HTTPException(status_code=409, detail={"reason": "period_closed"})
    conn.execute(
        "INSERT INTO period_limit (portfolio_id, period_id, max_buy_amount, max_sell_amount, max_orders) "
        "VALUES (%s, %s, %s, %s, %s) "
        "ON CONFLICT (portfolio_id, period_id) DO UPDATE SET max_buy_amount = EXCLUDED.max_buy_amount, "
        "max_sell_amount = EXCLUDED.max_sell_amount, max_orders = EXCLUDED.max_orders, set_at = now()",
        (session["portfolio_id"], period["id"], body.max_buy_amount, body.max_sell_amount, body.max_orders),
    )
    # The clock was waiting at this period's start: setting its limit lets it run again.
    resumed = conn.execute(
        "UPDATE sim_session SET status = 'running' WHERE id = %s AND status = 'awaiting_limits' "
        "AND sim_time >= %s AND sim_time < %s RETURNING id",
        (session_id, period["starts_at"], period["ends_at"]),
    ).fetchone()
    if resumed is not None:
        background.add_task(runner.ensure, session_id)
