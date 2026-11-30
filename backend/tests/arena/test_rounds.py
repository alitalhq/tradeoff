from datetime import timedelta
from decimal import Decimal

import pytest

from app.arena.crypto import encrypt_key
from app.arena.llm import LlmError, LlmReply
from app.arena.rounds import run_round_if_due
from app.replay.engine import run_tick
from tests.arena.fixtures import DAY, START, build, set_clock
from tests.factories import add_competitor, make_agent, make_credential, make_user

KEY = "sk-live-secret-key-123456"
BUY = '{"actions": [{"symbol": "TKR_01", "side": "buy", "percent": 50}], "rationale": "go", "lesson": "Patience pays."}'


class FakeLlm:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, provider, model_code, api_key, system, user, **kwargs):
        self.calls.append(api_key)
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return LlmReply(reply, 100, 20, {"ok": True})


@pytest.fixture
def comp(committed):
    c = build(committed)
    committed.execute("UPDATE user_api_credential SET encrypted_key = %s", (encrypt_key(KEY),))
    set_clock(committed, c["session"], START)
    return c


def decisions(db, competitor):
    return db.execute("SELECT * FROM agent_decision WHERE competitor_id = %s ORDER BY sim_time", (competitor,)).fetchall()


def equity_times(db, competitor):
    return [r["sim_time"] for r in db.execute(
        "SELECT sim_time FROM competitor_equity WHERE competitor_id = %s ORDER BY sim_time", (competitor,)).fetchall()]


def test_first_round_at_start(committed, comp):
    llm = FakeLlm([BUY])
    messages = run_round_if_due(comp["session"], complete=llm)
    assert llm.calls == [KEY]
    [d] = decisions(committed, comp["competitor"])
    assert d["error"] is None and d["rationale"] == "go" and d["sim_time"] == START
    assert d["context_max_ts"] <= START and len(bytes(d["context_hash"])) == 32
    assert equity_times(committed, comp["competitor"]) == [START]
    assert equity_times(committed, comp["human"]) == [START]
    assert [(m.type, m.competitor_id, m.actions) for m in messages] == [("decision", comp["competitor"], 1)]


def test_decision_places_cited_order_that_fills_next_tick(committed, comp):
    run_round_if_due(comp["session"], complete=FakeLlm([BUY]))
    order = committed.execute("SELECT * FROM trade_order WHERE portfolio_id = %s", (comp["portfolio"],)).fetchone()
    assert order["decision_id"] == decisions(committed, comp["competitor"])[0]["id"]
    assert order["side"] == "buy" and order["status"] == "pending"
    run_tick(comp["session"])
    status = committed.execute("SELECT status FROM trade_order WHERE id = %s", (order["id"],)).fetchone()["status"]
    assert status == "filled"


def test_lesson_stored(committed, comp):
    run_round_if_due(comp["session"], complete=FakeLlm([BUY]))
    row = committed.execute("SELECT * FROM agent_lesson WHERE agent_id = %s", (comp["agent"],)).fetchone()
    assert row["lesson"] == "Patience pays." and row["created_at_sim"] == START
    assert row["source_decision_id"] == decisions(committed, comp["competitor"])[0]["id"]


def test_not_due_until_interval_passes(committed, comp):
    llm = FakeLlm([BUY])
    run_round_if_due(comp["session"], complete=llm)
    set_clock(committed, comp["session"], START + timedelta(hours=12))
    assert run_round_if_due(comp["session"], complete=llm) == []
    set_clock(committed, comp["session"], START + DAY)
    run_round_if_due(comp["session"], complete=llm)
    assert len(llm.calls) == 2


def test_restart_mid_round_calls_only_undecided(committed, comp):
    other_owner = make_user(committed)
    other_agent = make_agent(committed, other_owner, comp["model"], make_credential(committed, other_owner))
    other = add_competitor(committed, comp["competition"], comp["session"], agent_id=other_agent)
    committed.execute("UPDATE user_api_credential SET encrypted_key = %s", (encrypt_key(KEY),))
    committed.execute(
        "INSERT INTO agent_decision (competitor_id, sim_time, context_hash, context_max_ts) VALUES (%s, %s, '\\x00', %s)",
        (comp["competitor"], START, START))
    llm = FakeLlm([BUY])
    run_round_if_due(comp["session"], complete=llm)
    assert len(llm.calls) == 1
    assert len(decisions(committed, other)) == 1 and len(decisions(committed, comp["competitor"])) == 1
    assert equity_times(committed, comp["competitor"]) == [START]


def test_failure_recorded_redacted_without_orders(committed, comp):
    messages = run_round_if_due(comp["session"], complete=FakeLlm([RuntimeError(f"boom with {KEY}")]))
    [d] = decisions(committed, comp["competitor"])
    assert d["error"] == "call_failed: RuntimeError"
    assert messages[0].error == "provider_error"
    assert committed.execute("SELECT count(*) AS n FROM trade_order").fetchone()["n"] == 0


def test_invalid_reply_holds(committed, comp):
    run_round_if_due(comp["session"], complete=FakeLlm(['{"actions": [{"symbol": "AAPLX", "side": "buy", "percent": 5}]}']))
    assert decisions(committed, comp["competitor"])[0]["error"] == "unknown_symbol"


def test_three_failures_disable_competitor(committed, comp):
    llm = FakeLlm([LlmError("http_500")])
    for day in range(3):
        set_clock(committed, comp["session"], START + day * DAY)
        run_round_if_due(comp["session"], complete=llm)
    disabled = committed.execute("SELECT disabled_at_sim FROM competitor WHERE id = %s",
                                 (comp["competitor"],)).fetchone()["disabled_at_sim"]
    assert disabled == START + 2 * DAY
    set_clock(committed, comp["session"], START + 3 * DAY)
    run_round_if_due(comp["session"], complete=llm)
    assert len(llm.calls) == 3
    assert equity_times(committed, comp["competitor"])[-1] == START + 3 * DAY


def test_success_resets_failure_count(committed, comp):
    llm = FakeLlm([LlmError("x"), LlmError("x"), BUY, LlmError("x")])
    for day in range(4):
        set_clock(committed, comp["session"], START + day * DAY)
        run_round_if_due(comp["session"], complete=llm)
    assert committed.execute("SELECT disabled_at_sim FROM competitor WHERE id = %s",
                             (comp["competitor"],)).fetchone()["disabled_at_sim"] is None


def test_paused_session_has_no_round(committed, comp):
    committed.execute("UPDATE sim_session SET status = 'paused' WHERE id = %s", (comp["session"],))
    llm = FakeLlm([BUY])
    assert run_round_if_due(comp["session"], complete=llm) == [] and llm.calls == []


def test_session_without_competition(committed, comp):
    from tests.factories import make_session
    plain = make_session(committed, comp["owner"], START)
    assert run_round_if_due(plain, complete=FakeLlm([BUY])) == []


def test_equity_values(committed, comp):
    run_round_if_due(comp["session"], complete=FakeLlm(['{"actions": [], "rationale": "hold", "lesson": null}']))
    row = committed.execute("SELECT equity FROM competitor_equity WHERE competitor_id = %s",
                            (comp["competitor"],)).fetchone()
    assert row["equity"] == Decimal("1000.00")


def test_broadcast_carries_only_an_error_code(committed, comp):
    messages = run_round_if_due(comp["session"], complete=FakeLlm([LlmError("http_402: account acme overdrawn")]))
    assert messages[0].error == "provider_error"
    assert decisions(committed, comp["competitor"])[0]["error"] == "http_402: account acme overdrawn"


def test_invalid_reply_broadcast_code(committed, comp):
    messages = run_round_if_due(comp["session"], complete=FakeLlm(["nope"]))
    assert messages[0].error == "invalid_reply"


def test_finished_session_gets_a_final_snapshot(committed, comp):
    run_round_if_due(comp["session"], complete=FakeLlm([BUY]))
    end = committed.execute("SELECT end_at FROM sim_session WHERE id = %s", (comp["session"],)).fetchone()["end_at"]
    committed.execute("UPDATE sim_session SET sim_time = end_at, status = 'finished' WHERE id = %s", (comp["session"],))
    llm = FakeLlm([BUY])
    assert run_round_if_due(comp["session"], complete=llm) == []
    assert llm.calls == []
    assert equity_times(committed, comp["competitor"])[-1] == end
    assert equity_times(committed, comp["human"])[-1] == end
