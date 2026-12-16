import pytest

from app.replay.runner import runner
from tests.factories import make_asset, make_user

KEY = "sk-test-key-000011112222"


@pytest.fixture(autouse=True)
def no_runner(monkeypatch):
    monkeypatch.setattr(runner, "ensure", lambda sid: None)


@pytest.fixture
def model_id(client, auth):
    return next(m["id"] for m in client.get("/api/llm-models", headers=auth).json()
                if m["model_code"] == "claude-sonnet-5-5")


def headers(user_id):
    from app.db import connect
    from tests.factories import login_headers

    with connect() as conn:
        return login_headers(conn, user_id)


def with_key(client, h):
    assert client.put("/api/credentials/anthropic", json={"api_key": KEY}, headers=h).status_code == 200


def create_agent(client, h, model_id, name="Dip buyer"):
    return client.post("/api/agents", json={"name": name, "model_id": model_id, "strategy_prompt": "Buy dips."},
                       headers=h)


def competition_payload(asset_ids, **overrides):
    body = {"start_at": "2019-01-07T00:00:00Z", "end_at": "2019-03-07T00:00:00Z", "bar_timeframe": "1d",
            "initial_cash": "10000", "asset_ids": asset_ids, "decision_interval_hours": 24, "anonymized": True}
    body.update(overrides)
    return body


@pytest.fixture
def assets(committed):
    return [make_asset(committed) for _ in range(3)]


@pytest.fixture
def competition(client, auth, assets):
    r = client.post("/api/competitions", json=competition_payload(assets, join_as_human=True), headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


def test_agent_needs_a_key(client, auth, model_id):
    r = create_agent(client, auth, model_id)
    assert r.status_code == 409 and r.json()["detail"]["reason"] == "credential_missing"


def test_create_list_update_delete_agent(client, auth, model_id):
    with_key(client, auth)
    agent = create_agent(client, auth, model_id).json()
    assert agent["model_code"] == "claude-sonnet-5-5" and agent["provider"] == "Anthropic"
    assert [a["id"] for a in client.get("/api/agents", headers=auth).json()] == [agent["id"]]
    r = client.patch(f"/api/agents/{agent['id']}", json={"strategy_prompt": "Sell rips."}, headers=auth)
    assert r.status_code == 200 and r.json()["strategy_prompt"] == "Sell rips."
    assert client.delete(f"/api/agents/{agent['id']}", headers=auth).status_code == 204


def test_duplicate_agent_name(client, auth, model_id):
    with_key(client, auth)
    create_agent(client, auth, model_id)
    r = create_agent(client, auth, model_id)
    assert r.status_code == 409 and r.json()["detail"]["reason"] == "name_taken"


def test_other_users_agent_is_404(client, auth, model_id, committed):
    with_key(client, auth)
    agent = create_agent(client, auth, model_id).json()
    stranger = headers(make_user(committed))
    assert client.patch(f"/api/agents/{agent['id']}", json={"name": "x"}, headers=stranger).status_code == 404


def test_strategy_prompt_limit(client, auth, model_id):
    with_key(client, auth)
    r = client.post("/api/agents", json={"name": "a", "model_id": model_id, "strategy_prompt": "x" * 4001},
                    headers=auth)
    assert r.status_code == 422


def test_create_competition(client, auth, competition, assets, committed):
    assert competition["status"] == "created" and competition["anonymized"] is True
    masks = sorted(a["masked_symbol"] for a in competition["assets"])
    assert masks == ["TKR_01", "TKR_02", "TKR_03"]
    assert [c["is_human"] for c in competition["competitors"]] == [True]
    periods = committed.execute("SELECT count(*) AS n FROM trading_period WHERE session_id = %s",
                                (competition["session_id"],)).fetchone()["n"]
    assert periods == 0


@pytest.mark.parametrize("overrides", [
    {"decision_interval_hours": 1},           # about 1400 rounds
    {"end_at": "2019-01-01T00:00:00Z"},
    {"asset_ids": []},
])
def test_competition_validation(client, auth, assets, overrides):
    body = competition_payload(assets)
    body.update(overrides)
    assert client.post("/api/competitions", json=body, headers=auth).status_code == 422


def test_too_many_assets(client, auth, committed):
    many = [make_asset(committed) for _ in range(11)]
    assert client.post("/api/competitions", json=competition_payload(many), headers=auth).status_code == 422


def test_join_with_agent(client, competition, model_id, committed):
    joiner = headers(make_user(committed))
    with_key(client, joiner)
    agent = create_agent(client, joiner, model_id).json()
    r = client.post(f"/api/competitions/{competition['id']}/join", json={"agent_id": agent["id"]}, headers=joiner)
    assert r.status_code == 200
    assert {c["agent_id"] for c in r.json()["competitors"]} == {None, agent["id"]}


def test_one_agent_per_user(client, competition, model_id, committed):
    joiner = headers(make_user(committed))
    with_key(client, joiner)
    a1 = create_agent(client, joiner, model_id, "one").json()
    a2 = create_agent(client, joiner, model_id, "two").json()
    client.post(f"/api/competitions/{competition['id']}/join", json={"agent_id": a1["id"]}, headers=joiner)
    r = client.post(f"/api/competitions/{competition['id']}/join", json={"agent_id": a2["id"]}, headers=joiner)
    assert r.status_code == 409 and r.json()["detail"]["reason"] == "one_agent_per_user"


def test_join_with_someone_elses_agent(client, auth, competition, model_id, committed):
    with_key(client, auth)
    agent = create_agent(client, auth, model_id).json()
    joiner = headers(make_user(committed))
    r = client.post(f"/api/competitions/{competition['id']}/join", json={"agent_id": agent["id"]}, headers=joiner)
    assert r.status_code == 404


def test_join_after_start(client, auth, competition, model_id, committed):
    client.post(f"/api/competitions/{competition['id']}/start", headers=auth)
    joiner = headers(make_user(committed))
    with_key(client, joiner)
    agent = create_agent(client, joiner, model_id).json()
    r = client.post(f"/api/competitions/{competition['id']}/join", json={"agent_id": agent["id"]}, headers=joiner)
    assert r.status_code == 409 and r.json()["detail"]["reason"] == "competition_started"


def test_start_and_pause_creator_only(client, auth, competition, committed):
    stranger = headers(make_user(committed))
    assert client.post(f"/api/competitions/{competition['id']}/start", headers=stranger).status_code == 404
    r = client.post(f"/api/competitions/{competition['id']}/start", headers=auth)
    assert r.status_code == 200 and r.json()["status"] == "running"
    assert client.post(f"/api/competitions/{competition['id']}/pause", headers=auth).json()["status"] == "paused"


def test_start_needs_competitors(client, auth, assets):
    comp = client.post("/api/competitions", json=competition_payload(assets), headers=auth).json()
    r = client.post(f"/api/competitions/{comp['id']}/start", headers=auth)
    assert r.status_code == 409 and r.json()["detail"]["reason"] == "no_competitors"


def test_listing_shows_open_and_mine(client, auth, competition, committed):
    other = headers(make_user(committed))
    assert [c["id"] for c in client.get("/api/competitions", headers=other).json()] == [competition["id"]]
    client.post(f"/api/competitions/{competition['id']}/start", headers=auth)
    assert client.get("/api/competitions", headers=other).json() == []
    assert [c["id"] for c in client.get("/api/competitions", headers=auth).json()] == [competition["id"]]


def test_started_competition_hidden_from_strangers(client, auth, competition, committed):
    client.post(f"/api/competitions/{competition['id']}/start", headers=auth)
    stranger = headers(make_user(committed))
    for path in ("", "/standings"):
        assert client.get(f"/api/competitions/{competition['id']}{path}", headers=stranger).status_code == 404


def test_member_sees_standings(client, competition, model_id, committed):
    joiner = headers(make_user(committed))
    with_key(client, joiner)
    agent = create_agent(client, joiner, model_id).json()
    client.post(f"/api/competitions/{competition['id']}/join", json={"agent_id": agent["id"]}, headers=joiner)
    rows = client.get(f"/api/competitions/{competition['id']}/standings", headers=joiner).json()
    assert len(rows) == 2 and {r["return_pct"] for r in rows} == {"0.00"}
    assert {r["name"] for r in rows} == {"Dip buyer", "Human"}


def test_decisions_only_for_own_competitor(client, auth, competition, model_id, committed):
    joiner = headers(make_user(committed))
    with_key(client, joiner)
    agent = create_agent(client, joiner, model_id).json()
    joined = client.post(f"/api/competitions/{competition['id']}/join", json={"agent_id": agent["id"]},
                         headers=joiner).json()
    mine = next(c["competitor_id"] for c in joined["competitors"] if c["agent_id"] == agent["id"])
    url = f"/api/competitions/{competition['id']}/decisions?competitor_id={mine}"
    assert client.get(url, headers=joiner).json() == []
    assert client.get(url, headers=auth).status_code == 404


def test_decisions_open_to_members_once_finished(client, auth, competition, model_id, committed):
    joiner = headers(make_user(committed))
    with_key(client, joiner)
    agent = create_agent(client, joiner, model_id).json()
    joined = client.post(f"/api/competitions/{competition['id']}/join", json={"agent_id": agent["id"]},
                         headers=joiner).json()
    theirs = next(c["competitor_id"] for c in joined["competitors"] if c["agent_id"] == agent["id"])
    url = f"/api/competitions/{competition['id']}/decisions?competitor_id={theirs}"
    assert client.get(url, headers=auth).status_code == 404
    committed.execute(
        "INSERT INTO agent_decision (competitor_id, sim_time, context_hash, context_max_ts, error) "
        "VALUES (%s, '2019-01-07', '\\x00', '2019-01-07', 'provider said: org acme has no credit left')", (theirs,))
    committed.execute("UPDATE sim_session SET status = 'finished' WHERE id = %s", (competition["session_id"],))
    seen = client.get(url, headers=auth)
    assert seen.status_code == 200
    assert [d["error"] for d in seen.json()] == ["provider_error"]  # the raw text stays with the owner
    assert [d["error"] for d in client.get(url, headers=joiner).json()] == ["provider said: org acme has no credit left"]
    stranger = headers(make_user(committed))
    assert client.get(url, headers=stranger).status_code == 404
    other = client.post("/api/competitions", json=competition_payload([make_asset(committed)]), headers=auth).json()
    wrong = f"/api/competitions/{other['id']}/decisions?competitor_id={theirs}"
    assert client.get(wrong, headers=auth).status_code == 404


def test_ws_member_allowed_stranger_rejected(client, competition, model_id, committed):
    from starlette.websockets import WebSocketDisconnect

    joiner_id = make_user(committed)
    joiner = headers(joiner_id)
    with_key(client, joiner)
    agent = create_agent(client, joiner, model_id).json()
    client.post(f"/api/competitions/{competition['id']}/join", json={"agent_id": agent["id"]}, headers=joiner)
    with client.websocket_connect(f"/ws/sessions/{competition['session_id']}", headers=joiner):
        pass
    stranger = make_user(committed)
    with pytest.raises(WebSocketDisconnect) as closed:
        with client.websocket_connect(f"/ws/sessions/{competition['session_id']}", headers=headers(stranger)) as ws:
            ws.receive_text()
    assert closed.value.code == 1008


def test_strategy_frozen_while_competing(client, auth, competition, model_id, committed):
    joiner = headers(make_user(committed))
    with_key(client, joiner)
    agent = create_agent(client, joiner, model_id).json()
    client.post(f"/api/competitions/{competition['id']}/join", json={"agent_id": agent["id"]}, headers=joiner)
    assert client.patch(f"/api/agents/{agent['id']}", json={"strategy_prompt": "Before start."},
                        headers=joiner).status_code == 200
    client.post(f"/api/competitions/{competition['id']}/start", headers=auth)
    r = client.patch(f"/api/agents/{agent['id']}", json={"strategy_prompt": "TKR_01 is Apple"}, headers=joiner)
    assert r.status_code == 409 and r.json()["detail"]["reason"] == "agent_competing"
    assert client.patch(f"/api/agents/{agent['id']}", json={"name": "Renamed"}, headers=joiner).status_code == 200
