"""Sign-in with username and password; the session lives in an httpOnly cookie."""

from fastapi import APIRouter, HTTPException, Response

from nawi.api.deps import DbDep, SettingsDep, UserDep
from nawi.auth import SESSION_COOKIE, create_token
from nawi.schemas import LoginIn, UserOut
from nawi.services.users import authenticate

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login")
def login(body: LoginIn, response: Response, db: DbDep, settings: SettingsDep) -> UserOut:
    user = authenticate(db, body.username, body.password)
    if user is None:
        raise HTTPException(401, "Usuario o contraseña incorrectos")
    response.set_cookie(
        SESSION_COOKIE,
        create_token(user.id, settings),
        max_age=settings.session_hours * 3600,
        httponly=True,
        samesite="lax",
        secure=bool(settings.static_dir),  # served over HTTPS when deployed
        path="/",
    )
    return user


@router.post("/logout", status_code=204)
def logout(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/me")
def me(user: UserDep) -> UserOut:
    return user
