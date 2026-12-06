"""Login sessions: an opaque random token in a cookie, only its sha256 in the database."""

import hashlib
import secrets
from datetime import timedelta

import psycopg

COOKIE_NAME = "tradeoff_session"
SESSION_TTL = timedelta(days=30)


def hash_token(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def create_session(conn: psycopg.Connection, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    conn.execute(
        "INSERT INTO user_session (user_id, token_hash, expires_at) VALUES (%s, %s, now() + %s)",
        (user_id, hash_token(token), SESSION_TTL),
    )
    return token


def user_for_token(conn: psycopg.Connection, token: str | None) -> int | None:
    if not token:
        return None
    row = conn.execute(
        "SELECT user_id FROM user_session WHERE token_hash = %s AND expires_at > now()",
        (hash_token(token),),
    ).fetchone()
    return row["user_id"] if row else None


def delete_session(conn: psycopg.Connection, token: str | None) -> None:
    if token:
        conn.execute("DELETE FROM user_session WHERE token_hash = %s", (hash_token(token),))


def prune_expired(conn: psycopg.Connection, user_id: int) -> None:
    conn.execute("DELETE FROM user_session WHERE user_id = %s AND expires_at <= now()", (user_id,))
