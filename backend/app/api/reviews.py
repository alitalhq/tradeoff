"""Report card: scorecard, rule reviews of closed trades and optional LLM commentary."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.deps import Conn
from app.api.sessions import load_session
from app.auth.deps import get_current_user
from app.market.models import NewsItem
from app.review.commentary import CommentaryError, write_commentary
from app.review.service import equity_curve, refresh_reviews, report
from app.types import Money

router = APIRouter(prefix="/sessions/{session_id}", tags=["report"])


class Scorecard(BaseModel):
    initial_cash: Money
    cash: Money
    market_value: Money
    equity: Money
    return_pct: Money
    realized_pnl: Money
    dividends: Money
    closed_trades: int
    wins: int
    losses: int
    win_rate_pct: Money | None
    avg_win: Money | None
    avg_loss: Money | None
    profit_factor: Money | None
    max_drawdown_pct: Money
    orders_placed: int
    orders_filled: int
    orders_rejected: int
    fees: Money


class FindingOut(BaseModel):
    code: str
    text: str


class TradeReviewOut(BaseModel):
    id: int
    asset_id: int
    symbol: str
    name: str
    opened_at: datetime
    closed_at: datetime
    quantity: Money
    exit_price: Money
    pnl: Money
    post_move_pct: Money | None
    findings: list[FindingOut]
    comment: str | None
    news: list[NewsItem]


class CommentOut(BaseModel):
    body: str
    model_code: str
    as_of_sim: datetime
    created_at: datetime


class ReportOut(BaseModel):
    as_of: datetime
    scorecard: Scorecard
    benchmark_pct: Money | None
    summary: list[FindingOut]
    trades: list[TradeReviewOut]
    comment: CommentOut | None


class CommentaryIn(BaseModel):
    model_id: int
    language: Literal["en", "tr"] = "en"


class EquityPoint(BaseModel):
    at: datetime
    equity: Money


STATUS = {"model_not_found": 404, "credential_missing": 409, "credentials_unavailable": 503,
          "nothing_to_review": 409, "clock_moved": 409, "llm_error": 502, "invalid_reply": 502}


@router.get("/report", response_model=ReportOut)
def get_report(*, session_id: int, user_id: int = Depends(get_current_user), conn: Conn):
    return report(conn, load_session(conn, session_id, user_id)["portfolio_id"])


@router.post("/report/refresh", response_model=ReportOut)
def refresh_report(*, session_id: int, user_id: int = Depends(get_current_user), conn: Conn):
    portfolio_id = load_session(conn, session_id, user_id)["portfolio_id"]
    refresh_reviews(conn, portfolio_id)
    return report(conn, portfolio_id)


@router.post("/report/commentary", response_model=ReportOut,
             responses={409: {}, 502: {"description": "The model failed or replied badly"}, 503: {}})
def request_commentary(*, session_id: int, body: CommentaryIn, user_id: int = Depends(get_current_user),
                       conn: Conn):
    portfolio_id = load_session(conn, session_id, user_id)["portfolio_id"]
    refresh_reviews(conn, portfolio_id)
    try:
        write_commentary(conn, user_id, portfolio_id, body.model_id, body.language)
    except CommentaryError as exc:
        detail = {"reason": exc.reason} | ({"message": exc.detail} if exc.detail else {})
        raise HTTPException(status_code=STATUS.get(exc.reason, 409), detail=detail) from exc
    return report(conn, portfolio_id)


@router.get("/equity", response_model=list[EquityPoint])
def get_equity(*, session_id: int, user_id: int = Depends(get_current_user), conn: Conn):
    return equity_curve(conn, load_session(conn, session_id, user_id)["portfolio_id"])
