import math
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Literal

import psycopg
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from pydantic import AwareDatetime, BaseModel, Field, model_validator

from app.api import replay
from app.api.deps import Conn
from app.api.schemas import MAX_REPLAY_DAYS
from app.arena.rounds import error_code
from app.auth.deps import get_current_user
from app.types import Money

router = APIRouter(prefix="/competitions", tags=["arena"])

MAX_ROUNDS = 500
MAX_ASSETS = 10


class CompetitionCreate(BaseModel):
    start_at: AwareDatetime
    end_at: AwareDatetime
    bar_timeframe: Literal["1h", "1d"] = "1d"
    initial_cash: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    asset_ids: list[int] = Field(min_length=1, max_length=MAX_ASSETS)
    decision_interval_hours: int = Field(ge=1, le=24 * 30)
    anonymized: bool = True
    join_as_human: bool = False

    @model_validator(mode="after")
    def check(self):
        if self.end_at <= self.start_at:
            raise ValueError("end_at must be after start_at")
        if (self.end_at - self.start_at).days > MAX_REPLAY_DAYS:
            raise ValueError(f"competitions can span at most {MAX_REPLAY_DAYS} days")
        rounds = math.ceil((self.end_at - self.start_at) / timedelta(hours=self.decision_interval_hours))
        if rounds > MAX_ROUNDS:
            raise ValueError(f"at most {MAX_ROUNDS} decision rounds; this setup has {rounds}")
        if len(set(self.asset_ids)) != len(self.asset_ids):
            raise ValueError("asset_ids must be unique")
        return self


class JoinIn(BaseModel):
    agent_id: int


class CompetitionAssetOut(BaseModel):
    asset_id: int
    symbol: str
    masked_symbol: str


class CompetitorOut(BaseModel):
    competitor_id: int
    agent_id: int | None
    name: str
    owner_user_id: int | None
    is_human: bool
    disabled_at_sim: datetime | None


class CompetitionOut(BaseModel):
    id: int
    created_by: int
    session_id: int
    anonymized: bool
    contaminated: bool
    decision_interval_hours: int
    status: str
    start_at: datetime
    end_at: datetime
    sim_time: datetime
    assets: list[CompetitionAssetOut]
    competitors: list[CompetitorOut]


class CompetitionSummary(BaseModel):
    id: int
    created_by: int
    anonymized: bool
    status: str
    start_at: datetime
    end_at: datetime
    competitors: int


class StandingOut(BaseModel):
    competitor_id: int
    agent_id: int | None
    name: str
    owner_user_id: int | None
    equity: Money
    return_pct: Money
    max_drawdown_pct: Money
    trade_count: int
    contaminated: bool
    disabled_at_sim: datetime | None


class DecisionOut(BaseModel):
    id: int
    sim_time: datetime
    rationale: str | None
    error: str | None
    orders: int
    prompt_tokens: int | None
    completion_tokens: int | None


BASE_SQL = """
SELECT comp.id, comp.created_by, comp.session_id, comp.anonymized, comp.contaminated,
       (extract(epoch FROM comp.decision_interval) / 3600)::int AS decision_interval_hours,
       s.status, s.start_at, s.end_at, s.sim_time
FROM competition comp JOIN sim_session s ON s.id = comp.session_id
"""

# Creator, or the owner of any competitor (agent owner or human portfolio user).
MEMBER_SQL = """
(comp.created_by = %(uid)s OR EXISTS (
    SELECT 1 FROM competitor c JOIN portfolio p ON p.id = c.portfolio_id LEFT JOIN agent a ON a.id = c.agent_id
    WHERE c.competition_id = comp.id AND coalesce(a.owner_user_id, p.user_id) = %(uid)s))
"""

COMPETITORS_SQL = """
SELECT c.id AS competitor_id, c.agent_id, coalesce(a.name, 'Human') AS name,
       coalesce(a.owner_user_id, p.user_id) AS owner_user_id, c.agent_id IS NULL AS is_human, c.disabled_at_sim
FROM competitor c JOIN portfolio p ON p.id = c.portfolio_id LEFT JOIN agent a ON a.id = c.agent_id
WHERE c.competition_id = %s ORDER BY c.id
"""


def _conflict(reason: str) -> HTTPException:
    return HTTPException(status_code=409, detail={"reason": reason})


def _load(conn, competition_id: int, user_id: int, *, open_ok: bool = False) -> dict:
    """Members (and anyone, for a competition still open to join when open_ok) or 404."""
    visible = MEMBER_SQL + (" OR s.status = 'created'" if open_ok else "")
    row = conn.execute(BASE_SQL + f" WHERE comp.id = %(cid)s AND ({visible})",
                       {"cid": competition_id, "uid": user_id}).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="competition not found")
    row["assets"] = conn.execute(
        "SELECT ca.asset_id, a.symbol, ca.masked_symbol FROM competition_asset ca JOIN asset a ON a.id = ca.asset_id "
        "WHERE ca.competition_id = %s ORDER BY ca.masked_symbol", (competition_id,)).fetchall()
    row["competitors"] = conn.execute(COMPETITORS_SQL, (competition_id,)).fetchall()
    return row


def _creator(conn, competition_id: int, user_id: int) -> dict:
    row = _load(conn, competition_id, user_id)
    if row["created_by"] != user_id:
        raise HTTPException(status_code=404, detail="competition not found")
    return row


@router.post("", status_code=status.HTTP_201_CREATED, response_model=CompetitionOut)
def create_competition(*, body: CompetitionCreate, user_id: int = Depends(get_current_user), conn: Conn):
    known = conn.execute("SELECT count(*) AS n FROM asset WHERE id = ANY(%s)", (body.asset_ids,)).fetchone()["n"]
    if known != len(body.asset_ids):
        raise HTTPException(status_code=404, detail="asset not found")
    # No trading periods: an unattended arena must never wait at a limit gate.
    session_id = conn.execute(
        "INSERT INTO sim_session (owner_user_id, mode, bar_timeframe, start_at, end_at, sim_time, status, initial_cash) "
        "VALUES (%s, 'replay', %s, %s, %s, %s, 'created', %s) RETURNING id",
        (user_id, body.bar_timeframe, body.start_at, body.end_at, body.start_at, body.initial_cash),
    ).fetchone()["id"]
    portfolio_id = conn.execute("INSERT INTO portfolio (session_id, user_id) VALUES (%s, %s) RETURNING id",
                                (session_id, user_id)).fetchone()["id"]
    conn.execute("INSERT INTO session_asset (session_id, asset_id) SELECT %s, unnest(%s::bigint[])",
                 (session_id, body.asset_ids))
    competition_id = conn.execute(
        "INSERT INTO competition (created_by, session_id, anonymized, decision_interval) "
        "VALUES (%s, %s, %s, make_interval(hours => %s)) RETURNING id",
        (user_id, session_id, body.anonymized, body.decision_interval_hours),
    ).fetchone()["id"]
    # Masks are handed out in random order so TKR_01 says nothing about which stock it is.
    conn.execute(
        "INSERT INTO competition_asset (competition_id, asset_id, masked_symbol) "
        "SELECT %s, id, 'TKR_' || lpad((row_number() OVER (ORDER BY random()))::text, 2, '0') "
        "FROM unnest(%s::bigint[]) AS id", (competition_id, body.asset_ids))
    if body.join_as_human:
        conn.execute("INSERT INTO competitor (competition_id, portfolio_id) VALUES (%s, %s)",
                     (competition_id, portfolio_id))
    return _load(conn, competition_id, user_id)


@router.get("", response_model=list[CompetitionSummary])
def list_competitions(*, user_id: int = Depends(get_current_user), conn: Conn):
    return conn.execute(
        "SELECT comp.id, comp.created_by, comp.anonymized, s.status, s.start_at, s.end_at, "
        "(SELECT count(*) FROM competitor c WHERE c.competition_id = comp.id) AS competitors "
        f"FROM competition comp JOIN sim_session s ON s.id = comp.session_id "
        f"WHERE s.status = 'created' OR {MEMBER_SQL} ORDER BY comp.id DESC LIMIT 100",
        {"uid": user_id},
    ).fetchall()


@router.get("/{competition_id}", response_model=CompetitionOut)
def get_competition(*, competition_id: int, user_id: int = Depends(get_current_user), conn: Conn):
    return _load(conn, competition_id, user_id, open_ok=True)


@router.post("/{competition_id}/join", response_model=CompetitionOut, responses={409: {}})
def join_competition(*, competition_id: int, body: JoinIn, user_id: int = Depends(get_current_user), conn: Conn):
    # Lock the session row: start takes the same lock, so nobody joins a competition mid-start.
    clock = conn.execute("SELECT s.status FROM competition comp JOIN sim_session s ON s.id = comp.session_id "
                         "WHERE comp.id = %s FOR UPDATE OF s", (competition_id,)).fetchone()
    if clock is not None and clock["status"] != "created":
        raise _conflict("competition_started")
    comp = _load(conn, competition_id, user_id, open_ok=True)
    if conn.execute("SELECT 1 FROM agent WHERE id = %s AND owner_user_id = %s",
                    (body.agent_id, user_id)).fetchone() is None:
        raise HTTPException(status_code=404, detail="agent not found")
    try:
        with conn.transaction():
            portfolio_id = conn.execute("INSERT INTO portfolio (session_id) VALUES (%s) RETURNING id",
                                        (comp["session_id"],)).fetchone()["id"]
            conn.execute("INSERT INTO competitor (competition_id, portfolio_id, agent_id) VALUES (%s, %s, %s)",
                         (competition_id, portfolio_id, body.agent_id))
    except psycopg.errors.UniqueViolation as exc:
        raise _conflict("already_joined") from exc
    except psycopg.errors.RaiseException as exc:
        raise _conflict(exc.diag.message_primary or "rejected") from exc
    return _load(conn, competition_id, user_id)


@router.post("/{competition_id}/start", response_model=CompetitionOut, responses={409: {}})
def start_competition(*, competition_id: int, background: BackgroundTasks,
                      user_id: int = Depends(get_current_user), conn: Conn):
    comp = _creator(conn, competition_id, user_id)
    if not comp["competitors"]:
        raise _conflict("no_competitors")
    replay.play(session_id=comp["session_id"], background=background, user_id=user_id, conn=conn)
    return _load(conn, competition_id, user_id)


@router.post("/{competition_id}/pause", response_model=CompetitionOut, responses={409: {}})
def pause_competition(*, competition_id: int, background: BackgroundTasks,
                      user_id: int = Depends(get_current_user), conn: Conn):
    comp = _creator(conn, competition_id, user_id)
    replay.pause(session_id=comp["session_id"], background=background, user_id=user_id, conn=conn)
    return _load(conn, competition_id, user_id)


@router.get("/{competition_id}/standings", response_model=list[StandingOut])
def standings(*, competition_id: int, user_id: int = Depends(get_current_user), conn: Conn):
    _load(conn, competition_id, user_id)
    return conn.execute(
        "SELECT st.competitor_id, st.agent_id, coalesce(a.name, 'Human') AS name, st.owner_user_id, st.equity, "
        "st.return_pct, st.max_drawdown_pct, st.trade_count, st.contaminated, st.disabled_at_sim "
        "FROM competition_standing st LEFT JOIN agent a ON a.id = st.agent_id "
        "WHERE st.competition_id = %s ORDER BY st.equity DESC, st.competitor_id", (competition_id,),
    ).fetchall()


@router.get("/{competition_id}/decisions", response_model=list[DecisionOut])
def decisions(*, competition_id: int, competitor_id: int = Query(), user_id: int = Depends(get_current_user),
              conn: Conn):
    comp = _load(conn, competition_id, user_id)
    # While it runs, only the owner sees a competitor's reasoning; once finished, every member does.
    row = conn.execute(
        "SELECT coalesce(a.owner_user_id, p.user_id) = %s AS own FROM competitor c "
        "JOIN portfolio p ON p.id = c.portfolio_id LEFT JOIN agent a ON a.id = c.agent_id "
        "WHERE c.id = %s AND c.competition_id = %s", (user_id, competitor_id, competition_id)).fetchone()
    if row is None or not (row["own"] or comp["status"] == "finished"):
        raise HTTPException(status_code=404, detail="competitor not found")
    rows = conn.execute(
        "SELECT d.id, d.sim_time, d.rationale, d.error, d.prompt_tokens, d.completion_tokens, "
        "(SELECT count(*) FROM trade_order o WHERE o.decision_id = d.id) AS orders "
        "FROM agent_decision d WHERE d.competitor_id = %s ORDER BY d.sim_time DESC LIMIT 200", (competitor_id,),
    ).fetchall()
    if not row["own"]:
        # The full provider error stays with the owner, as in the round broadcasts.
        for r in rows:
            r["error"] = error_code(r["error"])
    return rows
