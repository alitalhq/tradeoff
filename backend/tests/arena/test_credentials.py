import pytest

from app.arena.crypto import decrypt_key, encrypt_key, redact
from tests.factories import make_agent, make_model

KEY = "sk-test-abcdefghijklmnop1234"


def test_encrypt_round_trip():
    token = encrypt_key(KEY)
    assert KEY.encode() not in token
    assert decrypt_key(token) == KEY


def test_redact_hides_key_and_fragments():
    text = f"bad key {KEY} and fragment {KEY[3:15]} here"
    out = redact(text, KEY)
    assert KEY not in out and KEY[3:15] not in out
    assert out.startswith("bad key ***")


def test_redact_without_secret_is_noop():
    assert redact("hello", "") == "hello"


def test_save_credential_stores_ciphertext(client, auth, user, committed):
    r = client.put("/api/credentials/anthropic", json={"api_key": KEY}, headers=auth)
    assert r.status_code == 200
    body = r.json()
    assert body["provider"] == "Anthropic" and body["key_last4"] == "1234"
    assert KEY not in r.text
    row = committed.execute("SELECT encrypted_key FROM user_api_credential WHERE user_id = %s", (user,)).fetchone()
    assert KEY.encode() not in bytes(row["encrypted_key"])
    assert decrypt_key(bytes(row["encrypted_key"])) == KEY


def test_save_replaces_existing(client, auth):
    client.put("/api/credentials/openai", json={"api_key": KEY}, headers=auth)
    client.put("/api/credentials/openai", json={"api_key": "sk-other-key-9999"}, headers=auth)
    listed = client.get("/api/credentials", headers=auth).json()
    assert [(c["provider"], c["key_last4"]) for c in listed] == [("OpenAI", "9999")]


def test_list_never_contains_key(client, auth):
    client.put("/api/credentials/anthropic", json={"api_key": KEY}, headers=auth)
    r = client.get("/api/credentials", headers=auth)
    assert KEY not in r.text and "encrypted" not in r.text


def test_unknown_provider_404(client, auth):
    assert client.put("/api/credentials/acme", json={"api_key": KEY}, headers=auth).status_code == 404


def test_short_key_rejected(client, auth):
    assert client.put("/api/credentials/anthropic", json={"api_key": "short"}, headers=auth).status_code == 422


def test_delete_credential(client, auth):
    client.put("/api/credentials/anthropic", json={"api_key": KEY}, headers=auth)
    assert client.delete("/api/credentials/anthropic", headers=auth).status_code == 204
    assert client.get("/api/credentials", headers=auth).json() == []


def test_delete_credential_in_use(client, auth, user, committed):
    client.put("/api/credentials/anthropic", json={"api_key": KEY}, headers=auth)
    cred = committed.execute("SELECT id FROM user_api_credential WHERE user_id = %s", (user,)).fetchone()["id"]
    make_agent(committed, user, make_model(committed), cred)
    r = client.delete("/api/credentials/anthropic", headers=auth)
    assert r.status_code == 409 and r.json()["detail"]["reason"] == "credential_in_use"


def test_missing_server_key_returns_503(client, auth, monkeypatch):
    from app.config import get_settings
    monkeypatch.setenv("CREDENTIAL_KEY", "")
    get_settings.cache_clear()
    try:
        r = client.put("/api/credentials/anthropic", json={"api_key": KEY}, headers=auth)
        assert r.status_code == 503 and r.json()["detail"]["reason"] == "credentials_unavailable"
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


def test_models_listed(client, auth):
    models = client.get("/api/llm-models", headers=auth).json()
    codes = {m["model_code"] for m in models}
    assert {"claude-opus-5-5", "gpt-6.2-sol"} <= codes
    assert all(m["knowledge_cutoff"] for m in models)
