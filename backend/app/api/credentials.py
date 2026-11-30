from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.api.deps import Conn
from app.arena.crypto import CredentialsUnavailable, encrypt_key
from app.auth.deps import get_current_user

router = APIRouter(tags=["arena"])


class CredentialIn(BaseModel):
    api_key: str = Field(min_length=8, max_length=400)


class CredentialOut(BaseModel):
    id: int
    provider: str
    key_last4: str
    created_at: datetime


class ModelOut(BaseModel):
    id: int
    provider: str
    model_code: str
    knowledge_cutoff: date


CREDENTIAL_SQL = """
SELECT c.id, p.name AS provider, c.key_last4, c.created_at
FROM user_api_credential c JOIN llm_provider p ON p.id = c.provider_id
WHERE c.user_id = %s
"""


def _provider_id(conn, name: str) -> int:
    row = conn.execute("SELECT id FROM llm_provider WHERE lower(name) = lower(%s)", (name,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="provider not found")
    return row["id"]


@router.get("/llm-models", response_model=list[ModelOut])
def list_models(*, user_id: int = Depends(get_current_user), conn: Conn):
    return conn.execute(
        "SELECT m.id, p.name AS provider, m.model_code, m.knowledge_cutoff "
        "FROM llm_model m JOIN llm_provider p ON p.id = m.provider_id ORDER BY p.name, m.model_code"
    ).fetchall()


@router.get("/credentials", response_model=list[CredentialOut])
def list_credentials(*, user_id: int = Depends(get_current_user), conn: Conn):
    return conn.execute(CREDENTIAL_SQL + " ORDER BY p.name", (user_id,)).fetchall()


@router.put("/credentials/{provider}", response_model=CredentialOut)
def save_credential(*, provider: str, body: CredentialIn, user_id: int = Depends(get_current_user), conn: Conn):
    provider_id = _provider_id(conn, provider)
    key = body.api_key.strip()
    try:
        token = encrypt_key(key)
    except CredentialsUnavailable as exc:
        raise HTTPException(status_code=503, detail={"reason": "credentials_unavailable"}) from exc
    conn.execute(
        "INSERT INTO user_api_credential (user_id, provider_id, encrypted_key, key_last4) VALUES (%s, %s, %s, %s) "
        "ON CONFLICT (user_id, provider_id) DO UPDATE SET encrypted_key = EXCLUDED.encrypted_key, "
        "key_last4 = EXCLUDED.key_last4, created_at = now()",
        (user_id, provider_id, token, key[-4:]),
    )
    return conn.execute(CREDENTIAL_SQL + " AND c.provider_id = %s", (user_id, provider_id)).fetchone()


@router.delete("/credentials/{provider}", status_code=status.HTTP_204_NO_CONTENT)
def delete_credential(*, provider: str, user_id: int = Depends(get_current_user), conn: Conn):
    provider_id = _provider_id(conn, provider)
    cred = conn.execute("SELECT id FROM user_api_credential WHERE user_id = %s AND provider_id = %s",
                        (user_id, provider_id)).fetchone()
    if cred is None:
        raise HTTPException(status_code=404, detail="credential not found")
    if conn.execute("SELECT 1 FROM agent WHERE credential_id = %s LIMIT 1", (cred["id"],)).fetchone():
        raise HTTPException(status_code=409, detail={"reason": "credential_in_use"})
    conn.execute("DELETE FROM user_api_credential WHERE id = %s", (cred["id"],))
