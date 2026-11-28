"""API key encryption. Keys are decrypted only right before a provider call."""

from cryptography.fernet import Fernet, InvalidToken

from app.config import get_settings

REDACTED = "***"
MIN_FRAGMENT = 8


class CredentialsUnavailable(Exception):
    """The server has no usable CREDENTIAL_KEY, or a stored key cannot be decrypted."""


def _fernet() -> Fernet:
    key = get_settings().credential_key
    if not key:
        raise CredentialsUnavailable("credentials_unavailable")
    try:
        return Fernet(key)
    except ValueError as exc:
        raise CredentialsUnavailable("credentials_unavailable") from exc


def encrypt_key(plain: str) -> bytes:
    return _fernet().encrypt(plain.encode())


def decrypt_key(token: bytes) -> str:
    try:
        return _fernet().decrypt(bytes(token)).decode()
    except InvalidToken as exc:
        raise CredentialsUnavailable("credentials_unavailable") from exc


def redact(text: str, secret: str) -> str:
    """Hide the secret and any 8+ character piece of it."""
    if not secret:
        return text
    out = text.replace(secret, REDACTED)
    for i in range(len(secret) - MIN_FRAGMENT + 1):
        out = out.replace(secret[i:i + MIN_FRAGMENT], REDACTED)
    return out
