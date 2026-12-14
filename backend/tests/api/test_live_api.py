from datetime import datetime, timedelta, timezone

import pytest

from app.api import sessions as sessions_api
from app.config import Settings
from tests.api.conftest import replay_payload


@pytest.fixture
def configured(monkeypatch):
    monkeypatch.setattr(sessions_api, "get_settings",
                        lambda: Settings(alpaca_api_key_id="kid", alpaca_api_secret_key="secret"))
    backfilled = []
    monkeypatch.setattr(sessions_api, "backfill", backfilled.append)
    return backfilled


def live_payload(asset_ids):
    return {"mode": "live", "bar_timeframe": "1m", "initial_cash": "5000", "asset_ids": asset_ids}


def test_live_refused_without_feed(client, auth, asset):
    r = client.post("/api/sessions", json=live_payload([asset]), headers=auth)
    assert r.status_code == 409 and r.json()["detail"]["reason"] == "live_unavailable"


def test_live_session_starts_now_and_runs(client, auth, asset, configured):
    before = datetime.now(timezone.utc)
    r = client.post("/api/sessions", json=live_payload([asset]), headers=auth)
    assert r.status_code == 201, r.text
    body = r.json()
    started = datetime.fromisoformat(body["start_at"].replace("Z", "+00:00"))
    assert before - timedelta(seconds=1) <= started <= datetime.now(timezone.utc)
    assert body["status"] == "running" and body["end_at"] is None and body["asset_ids"] == [asset]
    assert configured == [body["id"]]


@pytest.mark.parametrize("extra", [{"start_at": "2019-01-02T21:00:00Z"}, {"period_length_days": 5},
                                   {"bar_timeframe": "1d"}, {"asset_ids": []}])
def test_live_payload_validated(client, auth, asset, configured, extra):
    r = client.post("/api/sessions", json={**live_payload([asset]), **extra}, headers=auth)
    assert r.status_code == 422


def test_stop_live_session(client, auth, asset, configured):
    sid = client.post("/api/sessions", json=live_payload([asset]), headers=auth).json()["id"]
    r = client.post(f"/api/sessions/{sid}/stop", headers=auth)
    assert r.status_code == 200 and r.json()["status"] == "finished"
    assert client.post(f"/api/sessions/{sid}/stop", headers=auth).json()["detail"]["reason"] == "session_finished"


def test_stop_refuses_replay(client, auth, session_id):
    r = client.post(f"/api/sessions/{session_id}/stop", headers=auth)
    assert r.status_code == 409 and r.json()["detail"]["reason"] == "not_live"


def test_live_order_stamped_with_now(client, auth, asset, configured):
    sid = client.post("/api/sessions", json=live_payload([asset]), headers=auth).json()["id"]
    before = datetime.now(timezone.utc)
    r = client.post(f"/api/sessions/{sid}/orders", json={"asset_id": asset, "side": "buy", "quantity": "1"},
                    headers=auth)
    placed = datetime.fromisoformat(r.json()["placed_at_sim"].replace("Z", "+00:00"))
    assert placed >= before - timedelta(milliseconds=5)


def test_list_sessions_newest_first(client, auth, asset):
    first = client.post("/api/sessions", json=replay_payload(), headers=auth).json()["id"]
    second = client.post("/api/sessions", json=replay_payload(initial_cash="2500"), headers=auth).json()["id"]
    listed = client.get("/api/sessions", headers=auth).json()
    assert [s["id"] for s in listed][:2] == [second, first]
    assert listed[0]["cash"] == "2500.00" and listed[0]["mode"] == "replay"


def test_live_status(client, auth):
    body = client.get("/api/live/status", headers=auth).json()
    assert set(body) == {"configured", "feed", "streams"}
