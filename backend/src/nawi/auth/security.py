"""Password hashes (Argon2) and the signed session token kept in an httpOnly cookie."""

import secrets
from datetime import UTC, datetime, timedelta
from functools import lru_cache

import jwt
from pwdlib import PasswordHash

from nawi.config import Settings

SESSION_COOKIE = "nawi_session"
_ALGORITHM = "HS256"


@lru_cache
def _hasher() -> PasswordHash:
    return PasswordHash.recommended()


def hash_password(password: str) -> str:
    return _hasher().hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher().verify(password, password_hash)
    except Exception:  # malformed hash: treat as a wrong password
        return False


@lru_cache
def _process_secret() -> str:
    return secrets.token_urlsafe(32)


def _secret(settings: Settings) -> str:
    return settings.session_secret or _process_secret()


def create_token(user_id: int, settings: Settings) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(hours=settings.session_hours),
    }
    return jwt.encode(payload, _secret(settings), algorithm=_ALGORITHM)


def read_token(token: str, settings: Settings) -> int | None:
    """The user id inside a valid, unexpired token; None otherwise."""
    try:
        payload = jwt.decode(token, _secret(settings), algorithms=[_ALGORITHM])
        return int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None
