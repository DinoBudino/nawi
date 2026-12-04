"""FastAPI dependencies. Override them in tests with `app.dependency_overrides`."""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from nawi.auth import SESSION_COOKIE, Scope, read_token
from nawi.config import Settings, get_settings
from nawi.repositories import Repositories, get_repositories
from nawi.schemas import UserOut

SettingsDep = Annotated[Settings, Depends(get_settings)]
ReposDep = Annotated[Repositories, Depends(get_repositories)]

# Who answers when sign-in is switched off (AUTH_REQUIRED=false, demo without a database).
GUEST = UserOut(
    id=0,
    username="invitado",
    full_name="Invitado",
    role="jefe_zonal",
    role_label="Jefe zonal",
    sede="Sede 2",
)


def get_db() -> Iterator[Session]:
    """A database session for the request; 503 when the database is not reachable."""
    from nawi.db import is_available, session_scope

    if not is_available():
        raise HTTPException(503, "Esta función necesita la base de datos (¿está Docker corriendo?)")
    with session_scope() as session:
        yield session


DbDep = Annotated[Session, Depends(get_db)]


def current_user(request: Request, settings: SettingsDep) -> UserOut:
    """The signed-in user, from the session cookie. 401 when missing or expired."""
    if not settings.auth_required:
        return GUEST
    token = request.cookies.get(SESSION_COOKIE)
    user_id = read_token(token, settings) if token else None
    if user_id is None:
        raise HTTPException(401, "Inicia sesión para continuar")
    from nawi.db import session_scope
    from nawi.services.users import get_user

    with session_scope() as session:
        user = get_user(session, user_id)
    if user is None:
        raise HTTPException(401, "Inicia sesión para continuar")
    return user


UserDep = Annotated[UserOut, Depends(current_user)]


def current_scope(user: UserDep) -> Scope:
    return Scope(user)


ScopeDep = Annotated[Scope, Depends(current_scope)]


def scoped_repositories(
    scope: ScopeDep, repos: Annotated[Repositories, Depends(get_repositories)]
) -> Repositories:
    from nawi.repositories.scoped import ScopedCatalog, ScopedZones

    return Repositories(
        ScopedZones(repos.zones, scope), repos.branches, ScopedCatalog(repos.catalog)
    )


ReposDep = Annotated[Repositories, Depends(scoped_repositories)]


def require_role(*roles: str):
    """Dependency that lets only these roles through (403 otherwise)."""

    def check(user: UserDep) -> UserOut:
        if user.role not in roles:
            raise HTTPException(403, "Tu perfil no tiene acceso a esta vista")
        return user

    return Depends(check)
