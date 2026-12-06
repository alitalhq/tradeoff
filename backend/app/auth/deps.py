from fastapi import HTTPException, Request

from app.api.deps import Conn
from app.auth.sessions import COOKIE_NAME, user_for_token


def get_current_user(request: Request, conn: Conn) -> int:
    """The logged-in user from the session cookie, or 401."""
    user_id = user_for_token(conn, request.cookies.get(COOKIE_NAME))
    if user_id is None:
        raise HTTPException(status_code=401, detail={"reason": "not_authenticated"})
    return user_id


def ws_user(conn, cookies: dict[str, str]) -> int | None:
    """WebSocket variant: the browser sends the same cookie with the handshake."""
    return user_for_token(conn, cookies.get(COOKIE_NAME))
