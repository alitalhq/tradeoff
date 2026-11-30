from datetime import datetime

import psycopg
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.api.deps import Conn
from app.auth.deps import get_current_user

router = APIRouter(prefix="/agents", tags=["arena"])

MAX_PROMPT = 4000


class AgentIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    model_id: int
    strategy_prompt: str = Field(min_length=1, max_length=MAX_PROMPT)


class AgentPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    model_id: int | None = None
    strategy_prompt: str | None = Field(default=None, min_length=1, max_length=MAX_PROMPT)


class AgentOut(BaseModel):
    id: int
    name: str
    model_id: int
    model_code: str
    provider: str
    strategy_prompt: str
    created_at: datetime


AGENT_SQL = """
SELECT a.id, a.name, a.model_id, m.model_code, p.name AS provider, a.strategy_prompt, a.created_at
FROM agent a JOIN llm_model m ON m.id = a.model_id JOIN llm_provider p ON p.id = m.provider_id
WHERE a.owner_user_id = %s
"""


def _conflict(reason: str) -> HTTPException:
    return HTTPException(status_code=409, detail={"reason": reason})


def _load(conn, agent_id: int, user_id: int) -> dict:
    row = conn.execute(AGENT_SQL + " AND a.id = %s", (user_id, agent_id)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="agent not found")
    return row


def _credential_for(conn, user_id: int, model_id: int) -> int:
    model = conn.execute("SELECT provider_id FROM llm_model WHERE id = %s", (model_id,)).fetchone()
    if model is None:
        raise HTTPException(status_code=404, detail="model not found")
    cred = conn.execute("SELECT id FROM user_api_credential WHERE user_id = %s AND provider_id = %s",
                        (user_id, model["provider_id"])).fetchone()
    if cred is None:
        raise _conflict("credential_missing")
    return cred["id"]


def _write(conn, sql: str, params: tuple) -> dict:
    try:
        with conn.transaction():
            return conn.execute(sql, params).fetchone()
    except psycopg.errors.UniqueViolation as exc:
        raise _conflict("name_taken") from exc
    except psycopg.errors.RaiseException as exc:
        raise _conflict(exc.diag.message_primary or "rejected") from exc


@router.get("", response_model=list[AgentOut])
def list_agents(*, user_id: int = Depends(get_current_user), conn: Conn):
    return conn.execute(AGENT_SQL + " ORDER BY a.created_at, a.id", (user_id,)).fetchall()


@router.post("", status_code=status.HTTP_201_CREATED, response_model=AgentOut, responses={409: {}})
def create_agent(*, body: AgentIn, user_id: int = Depends(get_current_user), conn: Conn):
    cred = _credential_for(conn, user_id, body.model_id)
    row = _write(conn, "INSERT INTO agent (owner_user_id, name, model_id, credential_id, strategy_prompt) "
                       "VALUES (%s, %s, %s, %s, %s) RETURNING id",
                 (user_id, body.name.strip(), body.model_id, cred, body.strategy_prompt))
    return _load(conn, row["id"], user_id)


@router.patch("/{agent_id}", response_model=AgentOut, responses={409: {}})
def update_agent(*, agent_id: int, body: AgentPatch, user_id: int = Depends(get_current_user), conn: Conn):
    current = _load(conn, agent_id, user_id)
    if body.strategy_prompt is not None and body.strategy_prompt != current["strategy_prompt"] and conn.execute(
        "SELECT 1 FROM competitor c JOIN competition comp ON comp.id = c.competition_id "
        "JOIN sim_session s ON s.id = comp.session_id "
        "WHERE c.agent_id = %s AND s.status NOT IN ('created', 'finished') LIMIT 1", (agent_id,),
    ).fetchone():
        # A mid-run edit could feed the agent what its owner learned by watching the competition.
        raise _conflict("agent_competing")
    model_id = body.model_id or current["model_id"]
    cred = _credential_for(conn, user_id, model_id)
    _write(conn, "UPDATE agent SET name = %s, model_id = %s, credential_id = %s, strategy_prompt = %s "
                 "WHERE id = %s RETURNING id",
           ((body.name or current["name"]).strip(), model_id, cred,
            body.strategy_prompt or current["strategy_prompt"], agent_id))
    return _load(conn, agent_id, user_id)


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT, responses={409: {}})
def delete_agent(*, agent_id: int, user_id: int = Depends(get_current_user), conn: Conn):
    _load(conn, agent_id, user_id)
    if conn.execute("SELECT 1 FROM competitor WHERE agent_id = %s LIMIT 1", (agent_id,)).fetchone():
        raise _conflict("agent_in_competition")
    conn.execute("DELETE FROM agent WHERE id = %s", (agent_id,))
