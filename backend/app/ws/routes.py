from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status

from app.auth.deps import ws_user
from app.db import connect
from app.ws.hub import hub

router = APIRouter()


@router.websocket("/ws/sessions/{session_id}")
async def session_socket(websocket: WebSocket, session_id: int, user_id: str | None = None):
    with connect() as conn:
        user = ws_user(conn, user_id)
        # The session owner, or anyone with a competitor in a competition on this session.
        owns = user is not None and conn.execute(
            """
            SELECT 1 FROM sim_session s WHERE s.id = %(sid)s AND (s.owner_user_id = %(uid)s OR EXISTS (
                SELECT 1 FROM competition comp
                JOIN competitor c ON c.competition_id = comp.id
                JOIN portfolio p ON p.id = c.portfolio_id
                LEFT JOIN agent a ON a.id = c.agent_id
                WHERE comp.session_id = s.id AND coalesce(a.owner_user_id, p.user_id) = %(uid)s))
            """, {"sid": session_id, "uid": user},
        ).fetchone() is not None
    if not owns:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await websocket.accept()
    queue = hub.subscribe(session_id)
    try:
        while True:
            await websocket.send_text(await queue.get())
    except WebSocketDisconnect:
        pass
    finally:
        hub.unsubscribe(session_id, queue)
