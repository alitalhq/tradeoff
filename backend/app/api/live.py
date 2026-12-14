"""Live mode: feed status and ending a live session."""

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel
from datetime import datetime

from app.api.deps import Conn
from app.api.schemas import SessionOut
from app.api.sessions import load_session
from app.auth.deps import get_current_user
from app.live.clock import stop_live, utcnow
from app.live.service import live
from app.ws.hub import hub
from app.ws.messages import ClockMessage

router = APIRouter(tags=["live"])


class StreamStatus(BaseModel):
    connected: bool
    symbols: list[str]
    last_message_at: datetime | None
    error: str | None


class LiveStatus(BaseModel):
    configured: bool
    feed: str
    streams: dict[str, StreamStatus]


@router.get("/live/status", response_model=LiveStatus)
def live_status(*, user_id: int = Depends(get_current_user)):
    return live.status()


@router.post("/sessions/{session_id}/stop", response_model=SessionOut, responses={409: {}})
def stop_session(*, session_id: int, background: BackgroundTasks, user_id: int = Depends(get_current_user),
                 conn: Conn):
    session = load_session(conn, session_id, user_id)
    if session["mode"] != "live":
        raise HTTPException(status_code=409, detail={"reason": "not_live"})
    if session["status"] == "finished":
        raise HTTPException(status_code=409, detail={"reason": "session_finished"})
    end = stop_live(conn, session_id, utcnow())
    background.add_task(hub.publish, session_id, ClockMessage(sim_time=end, status="finished"))
    background.add_task(live.notify)
    return load_session(conn, session_id, user_id)
