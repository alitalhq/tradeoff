from urllib.parse import urlsplit

from starlette.types import ASGIApp, Receive, Scope, Send

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def origin_allowed(headers: dict[bytes, bytes]) -> bool:
    """A browser always sends Origin on cross-site writes; it must name this host.

    Requests without Origin (curl, tests) carry no ambient cookie risk and pass. The reverse proxy
    must forward the original Host header for this to hold in production.
    """
    origin = headers.get(b"origin")
    if origin is None:
        return True
    host = headers.get(b"host", b"").decode("latin-1").lower()
    return urlsplit(origin.decode("latin-1")).netloc.lower() == host


class OriginCheckMiddleware:
    """Refuses state-changing requests and WebSocket handshakes from another origin."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] not in SAFE_METHODS:
            if not origin_allowed(dict(scope["headers"])):
                await send({"type": "http.response.start", "status": 403,
                            "headers": [(b"content-type", b"application/json")]})
                await send({"type": "http.response.body", "body": b'{"detail":{"reason":"bad_origin"}}'})
                return
        elif scope["type"] == "websocket" and not origin_allowed(dict(scope["headers"])):
            await send({"type": "websocket.close", "code": 1008})
            return
        await self.app(scope, receive, send)
