import json

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status

from app.auth.deps import ws_user
from app.db import connect
from app.ws.hub import hub

router = APIRouter()

# Per-portfolio messages; everything else (clock, bars, news, periods, decisions) is shared.
PRIVATE_TYPES = {"fill", "adjustment"}

# The session owner, or anyone with a competitor in a competition on this session.
ACCESS_SQL = """
SELECT 1 FROM sim_session s WHERE s.id = %(sid)s AND (s.owner_user_id = %(uid)s OR EXISTS (
    SELECT 1 FROM competition comp
    JOIN competitor c ON c.competition_id = comp.id
    JOIN portfolio p ON p.id = c.portfolio_id
    LEFT JOIN agent a ON a.id = c.agent_id
    WHERE comp.session_id = s.id AND coalesce(a.owner_user_id, p.user_id) = %(uid)s))
"""

# Portfolios in the session that belong to the viewer, directly or through their agent.
OWN_PORTFOLIOS_SQL = """
SELECT p.id FROM portfolio p
LEFT JOIN competitor c ON c.portfolio_id = p.id
LEFT JOIN agent a ON a.id = c.agent_id
WHERE p.session_id = %(sid)s AND coalesce(a.owner_user_id, p.user_id) = %(uid)s
"""


def visible(payload: str, portfolios: set[int]) -> bool:
    """Fills and adjustments reveal what a rival trades, so only their owner receives them."""
    msg = json.loads(payload)
    return msg.get("type") not in PRIVATE_TYPES or msg.get("portfolio_id") in portfolios


@router.websocket("/ws/sessions/{session_id}")
async def session_socket(websocket: WebSocket, session_id: int, user_id: str | None = None):
    with connect() as conn:
        user = ws_user(conn, user_id)
        params = {"sid": session_id, "uid": user}
        allowed = user is not None and conn.execute(ACCESS_SQL, params).fetchone() is not None
        portfolios = {r["id"] for r in conn.execute(OWN_PORTFOLIOS_SQL, params).fetchall()} if allowed else set()
    if not allowed:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await websocket.accept()
    queue = hub.subscribe(session_id)
    try:
        while True:
            payload = await queue.get()
            if visible(payload, portfolios):
                await websocket.send_text(payload)
    except WebSocketDisconnect:
        pass
    finally:
        hub.unsubscribe(session_id, queue)
