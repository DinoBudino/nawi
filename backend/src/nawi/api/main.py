"""FastAPI application. Interactive docs at http://localhost:8000/docs

In production (see the Dockerfile) the same app also serves the built frontend and can ask
for a password, so the whole of Ñawi lives behind one address.
"""

import base64
import secrets
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from nawi import __version__
from nawi.api.deps import current_user
from nawi.api.routes import (
    activities,
    assignments,
    assistant,
    auth,
    branches,
    catalog,
    health,
    plan,
    portfolio,
    zones,
)
from nawi.config import Settings, get_settings

# Platforms check this path to know the service is up; it reveals nothing.
OPEN_PATHS = ("/api/health",)


def _authorized(header: str | None, settings: Settings) -> bool:
    if not header or not header.startswith("Basic "):
        return False
    try:
        user, _, password = base64.b64decode(header[6:]).decode("utf-8").partition(":")
    except ValueError:
        return False
    return secrets.compare_digest(user, settings.app_user) and secrets.compare_digest(
        password, settings.app_password
    )


def _add_password(app: FastAPI, settings: Settings) -> None:
    """Ask for a password on every page and request (the browser shows its login box)."""

    @app.middleware("http")
    async def require_password(request: Request, call_next):
        if request.url.path in OPEN_PATHS or _authorized(
            request.headers.get("authorization"), settings
        ):
            return await call_next(request)
        return Response(
            status_code=401, headers={"WWW-Authenticate": 'Basic realm="Nawi", charset="UTF-8"'}
        )


def _serve_frontend(app: FastAPI, folder: Path) -> None:
    """The built React app: files as they are, and index.html for every other page."""
    app.mount("/assets", StaticFiles(directory=folder / "assets"), name="assets")
    index = folder / "index.html"

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str):
        if path.startswith("api/"):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        file = (folder / path).resolve()
        if path and file.is_file() and file.is_relative_to(folder.resolve()):
            return FileResponse(file)
        return FileResponse(index)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Ñawi API", version=__version__)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["*"],
    )
    if settings.app_password:
        _add_password(app, settings)
    app.include_router(health.router, prefix="/api")
    app.include_router(auth.router, prefix="/api")
    # Everything else needs a signed-in user (see nawi.auth for what each role sees).
    signed_in = [Depends(current_user)]
    for module in (zones, plan, branches, assistant, catalog, portfolio, activities, assignments):
        app.include_router(module.router, prefix="/api", dependencies=signed_in)
    static = Path(settings.static_dir) if settings.static_dir else None
    if static and (static / "index.html").is_file():
        _serve_frontend(app, static)
    return app


app = create_app()
