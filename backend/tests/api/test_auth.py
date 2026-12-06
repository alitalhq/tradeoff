from datetime import timedelta

import pytest

from app.auth.sessions import COOKIE_NAME, hash_token
from tests.api.conftest import replay_payload
from tests.factories import login_headers, make_user

ACCOUNT = {"email": "Trader@Example.com", "password": "correct horse", "display_name": "Trader"}


@pytest.fixture
def prod(monkeypatch):
    from app.config import get_settings

    monkeypatch.setenv("APP_ENV", "prod")
    get_settings.cache_clear()
    yield
    monkeypatch.undo()
    get_settings.cache_clear()


def register(client, **overrides):
    return client.post("/api/auth/register", json={**ACCOUNT, **overrides})


def set_cookie(response) -> str:
    return response.headers["set-cookie"]


def test_register_logs_in_and_me_returns_the_account(client, committed):
    r = register(client)
    assert r.status_code == 201
    assert r.json()["email"] == "trader@example.com"  # stored trimmed and lower-cased
    cookie = set_cookie(r)
    assert f"{COOKIE_NAME}=" in cookie and "HttpOnly" in cookie and "SameSite=lax" in cookie
    assert "Secure" not in cookie  # test env serves plain http

    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json() == {"id": r.json()["id"], "email": r.json()["email"], "display_name": "Trader"}


def test_password_is_stored_as_argon2_and_token_as_hash(client, committed):
    user_id = register(client).json()["id"]
    stored = committed.execute("SELECT password_hash FROM app_user WHERE id = %s", (user_id,)).fetchone()
    assert stored["password_hash"].startswith("$argon2id$")
    token = client.cookies[COOKIE_NAME]
    row = committed.execute("SELECT token_hash FROM user_session WHERE user_id = %s", (user_id,)).fetchone()
    assert bytes(row["token_hash"]) == hash_token(token)


def test_email_taken_is_case_insensitive(client, committed):
    register(client)
    client.cookies.clear()
    r = register(client, email="TRADER@example.com")
    assert r.status_code == 409 and r.json()["detail"] == {"reason": "email_taken"}


@pytest.mark.parametrize("override", [
    {"password": "short"},
    {"password": "x" * 129},
    {"display_name": ""},
    {"email": "not-an-email"},
])
def test_register_validation(client, committed, override):
    assert register(client, **override).status_code == 422


def test_bad_login_never_says_which_part_was_wrong(client, committed):
    register(client)
    client.cookies.clear()
    wrong_password = client.post("/api/auth/login", json={"email": ACCOUNT["email"], "password": "wrong pass"})
    unknown = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "wrong pass"})
    assert wrong_password.status_code == unknown.status_code == 401
    assert wrong_password.json() == unknown.json() == {"detail": {"reason": "invalid_credentials"}}
    assert "set-cookie" not in wrong_password.headers


def test_login_then_logout_revokes_the_session(client, committed):
    register(client)
    client.cookies.clear()
    r = client.post("/api/auth/login", json={"email": "trader@EXAMPLE.com", "password": ACCOUNT["password"]})
    assert r.status_code == 200 and client.get("/api/auth/me").status_code == 200
    token = client.cookies[COOKIE_NAME]

    out = client.post("/api/auth/logout")
    assert out.status_code == 204 and 'Max-Age=0' in set_cookie(out)
    gone = committed.execute("SELECT count(*) AS n FROM user_session WHERE token_hash = %s",
                             (hash_token(token),)).fetchone()["n"]
    assert gone == 0
    # A copy of the old cookie is useless now.
    assert client.get("/api/auth/me", headers={"Cookie": f"{COOKIE_NAME}={token}"}).status_code == 401


def test_logout_without_session_is_still_204(client, committed):
    assert client.post("/api/auth/logout").status_code == 204


def test_expired_session_is_rejected(client, committed):
    headers = login_headers(committed, make_user(committed))
    committed.execute("UPDATE user_session SET created_at = now() - interval '31 days', "
                      "expires_at = now() - interval '1 day'")
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_unknown_token_and_no_cookie_are_401(client, committed):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Cookie": f"{COOKIE_NAME}=forged"}).status_code == 401


def test_x_user_id_header_no_longer_picks_the_user(client, user):
    assert client.post("/api/sessions", json=replay_payload(), headers={"X-User-Id": str(user)}).status_code == 401


def test_explicit_cookie_header_wins_over_the_jar(client, committed):
    register(client)  # jar now holds the registered user's cookie
    other = make_user(committed, email="other@example.com")
    me = client.get("/api/auth/me", headers=login_headers(committed, other))
    assert me.json()["id"] == other


def test_cross_origin_writes_are_refused(client, committed):
    evil = {"Origin": "https://evil.example"}
    assert client.post("/api/auth/register", json=ACCOUNT, headers=evil).status_code == 403
    assert client.post("/api/auth/login", json=ACCOUNT, headers=evil).status_code == 403
    same = {"Origin": "http://testserver"}
    assert client.post("/api/auth/register", json=ACCOUNT, headers=same).status_code == 201
    # Reads are not state changing and stay allowed.
    assert client.get("/api/auth/me", headers=evil).status_code == 200


def test_cookie_is_secure_in_prod(client, committed, prod):
    assert "Secure" in set_cookie(register(client))


def test_expired_rows_are_pruned_on_login(client, committed):
    user_id = register(client).json()["id"]
    committed.execute("UPDATE user_session SET created_at = now() - interval '31 days', "
                      "expires_at = now() - interval '1 day'")
    client.cookies.clear()
    client.post("/api/auth/login", json={"email": ACCOUNT["email"], "password": ACCOUNT["password"]})
    rows = committed.execute("SELECT expires_at > now() AS live FROM user_session WHERE user_id = %s",
                             (user_id,)).fetchall()
    assert [r["live"] for r in rows] == [True]


def test_session_lifetime_is_thirty_days(client, committed):
    register(client)
    row = committed.execute("SELECT expires_at - created_at AS ttl FROM user_session").fetchone()
    assert row["ttl"] == timedelta(days=30)
