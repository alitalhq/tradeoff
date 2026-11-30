"""Lockstep decision rounds. The runner calls this before every tick, so the clock never moves
while an agent is still thinking, and every decision is stamped with the same session time."""

import hashlib
import json
import logging
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass
from datetime import datetime

from app.arena import llm
from app.arena.context import Context, build_context
from app.arena.crypto import CredentialsUnavailable, decrypt_key, redact
from app.arena.decision import Decision, DecisionError, parse_decision, size_orders
from app.db import connect
from app.trading.errors import OrderRejected
from app.trading.orders import place_order
from app.ws.messages import DecisionMessage, ServerMessage

log = logging.getLogger(__name__)

MAX_WORKERS = 8
CALL_TIMEOUT = 60
ROUND_TIMEOUT = 90
MAX_FAILURES = 3

DUE_SQL = """
SELECT comp.id AS competition_id, comp.decision_interval, s.sim_time, s.status,
       (SELECT max(e.sim_time) FROM competitor_equity e JOIN competitor c ON c.id = e.competitor_id
        WHERE c.competition_id = comp.id) AS last_round
FROM competition comp JOIN sim_session s ON s.id = comp.session_id
WHERE comp.session_id = %s
"""

# Enabled agent competitors that have not decided at this instant yet.
PENDING_SQL = """
SELECT c.id, c.portfolio_id, c.agent_id, pr.name AS provider, m.model_code, cred.encrypted_key
FROM competitor c
JOIN agent a ON a.id = c.agent_id
JOIN llm_model m ON m.id = a.model_id
JOIN llm_provider pr ON pr.id = m.provider_id
JOIN user_api_credential cred ON cred.id = a.credential_id
WHERE c.competition_id = %s AND c.disabled_at_sim IS NULL
  AND NOT EXISTS (SELECT 1 FROM agent_decision d WHERE d.competitor_id = c.id AND d.sim_time = %s)
ORDER BY c.id
"""


@dataclass
class _Job:
    competitor_id: int
    portfolio_id: int
    agent_id: int
    provider: str
    model_code: str
    key: str | None
    context: Context | None
    error: str | None = None
    reply: llm.LlmReply | None = None


def run_round_if_due(session_id: int, *, complete=None) -> list[ServerMessage]:
    complete = complete or llm.complete
    with connect() as conn:
        due = conn.execute(DUE_SQL, (session_id,)).fetchone()
        if due is None or due["status"] not in ("running", "finished"):
            return []
        clock: datetime = due["sim_time"]
        if due["status"] == "finished":
            # Final standings: one snapshot at the end, no agent calls.
            if due["last_round"] != clock:
                with conn.transaction():
                    _snapshot_equity(conn, due["competition_id"], session_id)
            return []
        if due["last_round"] is not None and clock < due["last_round"] + due["decision_interval"]:
            return []
        if due["last_round"] == clock:
            return []
        jobs = [_prepare(conn, row) for row in conn.execute(PENDING_SQL, (due["competition_id"], clock)).fetchall()]

    _call_all(jobs, complete)

    messages: list[ServerMessage] = []
    with connect() as conn:
        for job in jobs:
            with conn.transaction():
                messages.append(_record(conn, job, clock))
        with conn.transaction():
            _snapshot_equity(conn, due["competition_id"], session_id)
    return messages


def _prepare(conn, row: dict) -> _Job:
    job = _Job(row["id"], row["portfolio_id"], row["agent_id"], row["provider"], row["model_code"], None, None)
    try:
        job.key = decrypt_key(row["encrypted_key"])
    except CredentialsUnavailable:
        job.error = "credentials_unavailable"
    job.context = build_context(conn, row["id"])
    return job


def _call_all(jobs: list[_Job], complete) -> None:
    runnable = [j for j in jobs if j.error is None]
    if not runnable:
        return
    pool = ThreadPoolExecutor(max_workers=min(MAX_WORKERS, len(runnable)))
    futures = {pool.submit(complete, j.provider, j.model_code, j.key, j.context.system, j.context.user,
                           schema=llm.DECISION_SCHEMA, timeout=CALL_TIMEOUT): j for j in runnable}
    done, _ = wait(futures, timeout=ROUND_TIMEOUT)
    for future, job in futures.items():
        if future not in done:
            job.error = "timeout"
            continue
        try:
            job.reply = future.result()
        except llm.LlmError as exc:
            job.error = redact(str(exc), job.key or "")[:500]
        except Exception as exc:  # a provider adapter bug must not stop the round
            job.error = f"call_failed: {type(exc).__name__}"
            log.warning("agent call failed for competitor %s: %s", job.competitor_id, job.error)
    pool.shutdown(wait=False, cancel_futures=True)


def _record(conn, job: _Job, clock: datetime) -> DecisionMessage:
    decision: Decision | None = None
    if job.error is None:
        try:
            decision = parse_decision(job.reply.text, job.context.symbols)
        except DecisionError as exc:
            job.error = exc.reason
    prompt = (job.context.system + "\n\n" + job.context.user).encode()
    raw = job.reply.raw if job.reply else None
    decision_id = conn.execute(
        "INSERT INTO agent_decision (competitor_id, sim_time, context_hash, context_max_ts, prompt_tokens, "
        "completion_tokens, raw_response, rationale, error) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (job.competitor_id, clock, hashlib.sha256(prompt).digest(), job.context.max_ts,
         job.reply.prompt_tokens if job.reply else None, job.reply.completion_tokens if job.reply else None,
         json.dumps(raw) if raw is not None else None, decision.rationale if decision else None, job.error),
    ).fetchone()["id"]

    placed = 0
    if decision is not None:
        for asset_id, side, qty in size_orders(conn, job.competitor_id, decision):
            try:
                place_order(conn, job.portfolio_id, asset_id, side, qty, decision_id=decision_id)
                placed += 1
            except OrderRejected as exc:
                log.info("agent order rejected for competitor %s: %s", job.competitor_id, exc.reason)
        if decision.lesson:
            conn.execute("INSERT INTO agent_lesson (agent_id, source_decision_id, lesson, created_at_sim) "
                         "VALUES (%s, %s, %s, %s)", (job.agent_id, decision_id, decision.lesson, clock))
    else:
        _disable_after_failures(conn, job.competitor_id, clock)
    return DecisionMessage(competitor_id=job.competitor_id, sim_time=clock, actions=placed,
                           error=error_code(job.error))


def error_code(error: str | None) -> str | None:
    """Coarse category for broadcast; the full text stays in agent_decision for the owner."""
    if error is None:
        return None
    if error in ("timeout", "credentials_unavailable", "refusal", "truncated"):
        return error
    if error in DecisionError.REASONS:
        return "invalid_reply"
    return "provider_error"


def _disable_after_failures(conn, competitor_id: int, clock: datetime) -> None:
    recent = conn.execute(
        "SELECT error FROM agent_decision WHERE competitor_id = %s ORDER BY sim_time DESC LIMIT %s",
        (competitor_id, MAX_FAILURES),
    ).fetchall()
    if len(recent) == MAX_FAILURES and all(r["error"] for r in recent):
        conn.execute("UPDATE competitor SET disabled_at_sim = %s WHERE id = %s", (clock, competitor_id))


def _snapshot_equity(conn, competition_id: int, session_id: int) -> None:
    conn.execute(
        """
        INSERT INTO competitor_equity (competitor_id, sim_time, equity)
        SELECT c.id, s.sim_time,
               p.cash + coalesce((SELECT sum(pos.net_qty * coalesce(latest_price_as_of(%s, pos.asset_id), 0))
                                  FROM position pos WHERE pos.portfolio_id = p.id), 0)
        FROM competitor c
        JOIN portfolio p ON p.id = c.portfolio_id
        JOIN sim_session s ON s.id = p.session_id
        WHERE c.competition_id = %s
        ON CONFLICT (competitor_id, sim_time) DO NOTHING
        """,
        (session_id, competition_id),
    )
