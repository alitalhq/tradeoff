"""Create a competition over the API, start it, and let the real runner play it to the end."""

import time
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.arena import llm
from app.config import get_settings
from tests.factories import login_headers, make_asset, make_bar, make_user

BUY = '{"actions": [{"symbol": "TKR_01", "side": "buy", "percent": 50}], "rationale": "go", "lesson": null}'


@pytest.fixture
def live_runner(monkeypatch):
    monkeypatch.setenv("REPLAY_RUNNER_ENABLED", "true")
    get_settings.cache_clear()
    calls = []

    def fake_complete(provider, model_code, api_key, system, user, **kwargs):
        calls.append(user)
        return llm.LlmReply(BUY, 10, 5, {})

    monkeypatch.setattr(llm, "complete", fake_complete)
    yield calls
    monkeypatch.undo()
    get_settings.cache_clear()


def test_competition_runs_to_the_end(committed, live_runner):
    from datetime import datetime, timezone

    from app.main import app

    start = datetime(2019, 1, 7, tzinfo=timezone.utc)
    creator, player = make_user(committed), make_user(committed)
    asset = make_asset(committed)
    for day in range(3):
        make_bar(committed, asset, start + timedelta(days=day, hours=14, minutes=30), 100 + day,
                 length=timedelta(hours=6, minutes=30))
    h_creator, h_player = login_headers(committed, creator), login_headers(committed, player)

    with TestClient(app) as client:
        comp = client.post("/api/competitions", headers=h_creator, json={
            "start_at": start.isoformat(), "end_at": (start + timedelta(days=3)).isoformat(),
            "initial_cash": "1000", "asset_ids": [asset], "decision_interval_hours": 24}).json()
        client.put("/api/credentials/anthropic", json={"api_key": "sk-e2e-key-12345678"}, headers=h_player)
        model = next(m["id"] for m in client.get("/api/llm-models", headers=h_player).json()
                     if m["provider"] == "Anthropic")
        agent = client.post("/api/agents", headers=h_player,
                            json={"name": "Bot", "model_id": model, "strategy_prompt": "Buy."}).json()
        client.post(f"/api/competitions/{comp['id']}/join", json={"agent_id": agent["id"]}, headers=h_player)
        client.put(f"/api/sessions/{comp['session_id']}/speed", json={"speed": "20"}, headers=h_creator)
        assert client.post(f"/api/competitions/{comp['id']}/start", headers=h_creator).status_code == 200

        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            state = client.get(f"/api/competitions/{comp['id']}", headers=h_player).json()
            if state["status"] == "finished":
                break
            time.sleep(0.05)
        standings = client.get(f"/api/competitions/{comp['id']}/standings", headers=h_player).json()

    assert state["status"] == "finished"
    assert len(live_runner) >= 3
    assert all("TKR_01" in prompt and asset_symbol_hidden(committed, asset, prompt) for prompt in live_runner)
    [row] = standings
    assert row["name"] == "Bot" and row["trade_count"] >= 1


def asset_symbol_hidden(db, asset_id, prompt):
    symbol = db.execute("SELECT symbol FROM asset WHERE id = %s", (asset_id,)).fetchone()["symbol"]
    return symbol not in prompt
