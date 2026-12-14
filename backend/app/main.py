import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import account, agents, auth, competitions, credentials, live, market, orders, replay, reviews, sessions
from app.auth.csrf import OriginCheckMiddleware
from app.config import get_settings
from app.db import connect
from app.live.crypto import crypto_feed
from app.live.service import live as live_service
from app.replay.runner import runner
from app.ws import routes as ws_routes



@asynccontextmanager
async def lifespan(_: FastAPI):
    if get_settings().runner_enabled:
        runner.attach(asyncio.get_running_loop())
        await runner.resume_running()
        live_service.attach(asyncio.get_running_loop())
        crypto_feed.attach(asyncio.get_running_loop())
    yield
    await crypto_feed.stop()
    await runner.stop_all()
    await live_service.stop()


app = FastAPI(title="TradeOff", version="0.1.0", lifespan=lifespan)
app.add_middleware(OriginCheckMiddleware)
app.include_router(auth.router, prefix="/api")
app.include_router(account.router, prefix="/api")
app.include_router(sessions.router, prefix="/api")
app.include_router(orders.router, prefix="/api")
app.include_router(market.router, prefix="/api")
app.include_router(replay.router, prefix="/api")
app.include_router(reviews.router, prefix="/api")
app.include_router(live.router, prefix="/api")
app.include_router(credentials.router, prefix="/api")
app.include_router(agents.router, prefix="/api")
app.include_router(competitions.router, prefix="/api")
app.include_router(ws_routes.router)


@app.get("/health")
def health() -> dict[str, str]:
    try:
        with connect() as conn:
            conn.execute("SELECT 1")
        db_status = "ok"
    except Exception:
        db_status = "unavailable"
    return {"status": "ok", "db": db_status}
