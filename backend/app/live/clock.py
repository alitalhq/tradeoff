"""Live sessions follow the wall clock. Each tick moves every running live session to `now`, fills
what can be filled, and reports the new clock. Bars are pushed by the feed as they arrive, because a
minute bar usually lands a few seconds after the clock has already passed its end."""

from datetime import datetime, timezone

import psycopg

from app.db import connect
from app.trading.fills import fill_pending_orders
from app.ws.messages import ClockMessage, FillMessage, ServerMessage


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def advance_live(conn: psycopg.Connection, session_id: int, now: datetime) -> list[ServerMessage]:
    s = conn.execute("SELECT mode, status, sim_time FROM sim_session WHERE id = %s FOR UPDATE",
                     (session_id,)).fetchone()
    if s is None or s["mode"] != "live" or s["status"] != "running":
        return []
    # The clock only moves forward (trg_session_clock_forward); a skewed host clock just holds it.
    new = max(now, s["sim_time"])
    conn.execute("UPDATE sim_session SET sim_time = %s WHERE id = %s", (new, session_id))
    fills = fill_pending_orders(conn, session_id)
    messages: list[ServerMessage] = [ClockMessage(sim_time=new, status="running")]
    messages += [FillMessage(portfolio_id=f.portfolio_id, order_id=f.order_id, status=f.status, price=f.price,
                             reason=f.reason) for f in fills]
    return messages


def running_live_sessions(conn: psycopg.Connection) -> list[int]:
    return [r["id"] for r in conn.execute(
        "SELECT id FROM sim_session WHERE mode = 'live' AND status = 'running' ORDER BY id").fetchall()]


def tick_all(now: datetime | None = None) -> dict[int, list[ServerMessage]]:
    """One committed tick per running live session, each in its own transaction."""
    now = now or utcnow()
    out: dict[int, list[ServerMessage]] = {}
    with connect() as conn:
        for session_id in running_live_sessions(conn):
            with conn.transaction():
                out[session_id] = advance_live(conn, session_id, now)
    return out


def stop_live(conn: psycopg.Connection, session_id: int, now: datetime) -> datetime:
    """End a live session at `now`: pending orders are cancelled and the clock stops for good."""
    s = conn.execute("SELECT sim_time FROM sim_session WHERE id = %s FOR UPDATE", (session_id,)).fetchone()
    end = max(now, s["sim_time"])
    conn.execute("UPDATE sim_session SET sim_time = %s, end_at = greatest(%s, start_at + interval '1 second'), "
                 "status = 'finished' WHERE id = %s", (end, end, session_id))
    conn.execute("UPDATE trade_order SET status = 'cancelled' WHERE status = 'pending' AND portfolio_id IN "
                 "(SELECT id FROM portfolio WHERE session_id = %s)", (session_id,))
    return end
