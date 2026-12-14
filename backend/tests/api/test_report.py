from datetime import timedelta

from tests.api.conftest import T0
from tests.factories import buy, make_bar, make_model, sell

DAY = timedelta(days=1)


def portfolio_of(committed, session_id):
    return committed.execute("SELECT id FROM portfolio WHERE session_id = %s", (session_id,)).fetchone()["id"]


def test_report_for_empty_session(client, auth, session_id):
    body = client.post(f"/api/sessions/{session_id}/report/refresh", headers=auth).json()
    assert body["trades"] == [] and body["comment"] is None
    assert body["scorecard"]["equity"] == "10000.00" and body["scorecard"]["closed_trades"] == 0
    assert [f["code"] for f in body["summary"]] == ["no_trades"]


def test_report_lists_reviewed_trades(client, auth, session_id, asset, committed):
    p = portfolio_of(committed, session_id)
    for i in range(1, 8):
        make_bar(committed, asset, T0 + i * DAY, open_=100 + i, close=100 + i)
    buy(committed, p, asset, 2, 101, T0 + DAY)
    sell(committed, p, asset, 2, 104, T0 + 3 * DAY)
    assert client.get(f"/api/sessions/{session_id}/report", headers=auth).json()["trades"] == []
    body = client.post(f"/api/sessions/{session_id}/report/refresh", headers=auth).json()
    trade = body["trades"][0]
    assert trade["pnl"] == "6.00" and trade["findings"][0]["code"] == "result"
    assert body["scorecard"]["realized_pnl"] == "6.00"
    curve = client.get(f"/api/sessions/{session_id}/equity", headers=auth).json()
    assert curve[0]["equity"] == "10000.00"


def test_commentary_needs_a_key(client, auth, session_id, committed):
    model = make_model(committed, "OpenAI")
    r = client.post(f"/api/sessions/{session_id}/report/commentary", json={"model_id": model}, headers=auth)
    assert r.status_code == 409 and r.json()["detail"]["reason"] == "credential_missing"


def test_report_is_private(client, session_id, committed):
    from tests.factories import login_headers, make_user

    stranger = login_headers(committed, make_user(committed))
    assert client.get(f"/api/sessions/{session_id}/report", headers=stranger).status_code == 404
    assert client.get(f"/api/sessions/{session_id}/report").status_code == 401
