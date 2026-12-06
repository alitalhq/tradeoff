import psycopg
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from app.api.deps import Conn
from app.api.schemas import LoginIn, RegisterIn, UserOut
from app.auth.deps import get_current_user
from app.auth.passwords import hash_password, verify_password
from app.auth.sessions import COOKIE_NAME, SESSION_TTL, create_session, delete_session, prune_expired
from app.config import get_settings

router = APIRouter(prefix="/auth", tags=["auth"])

INVALID = HTTPException(status_code=401, detail={"reason": "invalid_credentials"})


def _set_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=get_settings().app_env not in ("dev", "test"),
        path="/",
    )


def _user(conn: psycopg.Connection, user_id: int) -> dict:
    return conn.execute("SELECT id, email::text AS email, display_name FROM app_user WHERE id = %s",
                        (user_id,)).fetchone()


@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=UserOut)
def register(body: RegisterIn, response: Response, conn: Conn):
    try:
        with conn.transaction():
            user_id = conn.execute(
                "INSERT INTO app_user (email, password_hash, display_name) VALUES (%s, %s, %s) RETURNING id",
                (body.email, hash_password(body.password), body.display_name),
            ).fetchone()["id"]
    except psycopg.errors.UniqueViolation:
        raise HTTPException(status_code=409, detail={"reason": "email_taken"}) from None
    _set_cookie(response, create_session(conn, user_id))
    return _user(conn, user_id)


@router.post("/login", response_model=UserOut)
def login(body: LoginIn, response: Response, conn: Conn):
    row = conn.execute("SELECT id, password_hash FROM app_user WHERE email = %s",
                       (body.email.strip(),)).fetchone()
    if not verify_password(row["password_hash"] if row else None, body.password):
        raise INVALID
    prune_expired(conn, row["id"])
    _set_cookie(response, create_session(conn, row["id"]))
    return _user(conn, row["id"])


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, conn: Conn):
    delete_session(conn, request.cookies.get(COOKIE_NAME))
    response.delete_cookie(COOKIE_NAME, path="/", httponly=True, samesite="lax")


@router.get("/me", response_model=UserOut)
def me(conn: Conn, user_id: int = Depends(get_current_user)):
    return _user(conn, user_id)
