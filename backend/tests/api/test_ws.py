from datetime import datetime, timezone

from app.ws.hub import hub
from app.ws.messages import ClockMessage


def test_ws_receives_published_message(client, auth, session_id):
    with client.websocket_connect(f"/ws/sessions/{session_id}", headers=auth) as ws:
        hub.publish(session_id, ClockMessage(sim_time=datetime(2019, 1, 3, tzinfo=timezone.utc), status="running"))
        assert ws.receive_json() == {"type": "clock", "sim_time": "2019-01-03T00:00:00Z", "status": "running"}


def test_fills_of_other_portfolios_are_filtered():
    from app.ws.routes import visible

    mine = '{"type": "fill", "portfolio_id": 1, "order_id": 5, "status": "filled", "price": "1", "reason": null}'
    theirs = mine.replace('"portfolio_id": 1', '"portfolio_id": 2')
    adjustment = '{"type": "adjustment", "portfolio_id": 2, "asset_id": 1}'
    clock = '{"type": "clock", "sim_time": "2019-01-01T00:00:00Z", "status": "running"}'
    assert visible(mine, {1}) and not visible(theirs, {1}) and not visible(adjustment, {1})
    assert visible(clock, {1})


def _closed_with_policy_violation(client, url, **kwargs) -> bool:
    import pytest
    from starlette.websockets import WebSocketDisconnect

    with pytest.raises(WebSocketDisconnect) as closed:
        with client.websocket_connect(url, **kwargs) as ws:
            ws.receive_text()
    return closed.value.code == 1008


def test_ws_without_session_cookie_is_closed(client, session_id):
    assert _closed_with_policy_violation(client, f"/ws/sessions/{session_id}")


def test_ws_from_another_origin_is_closed(client, auth, session_id):
    headers = {**auth, "Origin": "https://evil.example"}
    assert _closed_with_policy_violation(client, f"/ws/sessions/{session_id}", headers=headers)
