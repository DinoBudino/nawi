"""Users: look-up and sign-in. Needs the database (the demo mode has no users)."""

from functools import lru_cache

from sqlalchemy import select
from sqlalchemy.orm import Session

from nawi.auth import hash_password, verify_password
from nawi.db.models import User
from nawi.schemas import ROLE_LABELS, UserOut


@lru_cache
def _dummy_hash() -> str:
    """Same work whether or not the user exists, so timing does not reveal usernames."""
    return hash_password("not-a-real-password")


def to_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        role=user.role,  # type: ignore[arg-type]
        role_label=ROLE_LABELS.get(user.role, user.role),
        branch=user.branch,
        sede=user.sede,
    )


def get_user(session: Session, user_id: int) -> UserOut | None:
    user = session.get(User, user_id)
    return to_out(user) if user and user.active else None


def authenticate(session: Session, username: str, password: str) -> UserOut | None:
    user = session.scalar(select(User).where(User.username == username.strip().lower()))
    if user is None or not user.active:
        verify_password(password, _dummy_hash())
        return None
    return to_out(user) if verify_password(password, user.password_hash) else None
