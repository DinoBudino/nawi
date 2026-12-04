"""Application settings, read from the `.env` file at the repository root."""

from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from nawi.paths import REPO_ROOT


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", extra="ignore")

    database_url: str = "postgresql+psycopg://nawi:nawi_local@localhost:55432/nawi"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    cors_origins: str = "http://localhost:5173"
    h3_resolution: int = 8
    k_anonymity: int = 10
    # SBS month used for loans per office (the latest published when this was written).
    sbs_year: int = 2026
    sbs_month: int = 10
    # OpenStreetMap as it was at this moment (Overpass "attic" query), so every computer
    # downloads the same points. Change it only together with data_manifest.json.
    osm_date: str = "2026-12-02T16:30:00Z"

    # ── deployment (all optional; empty = local development) ──────────────────
    # Folder with the built frontend (frontend/dist); the API then serves the app too.
    static_dir: str = ""
    # When set, the whole app asks for this password (HTTP basic auth, user `app_user`).
    app_password: str = ""
    app_user: str = "nawi"
    # True on a public demo: the catalogue can be read but not changed.
    catalog_read_only: bool = False

    # ── sign-in (advisors, branch leaders, zonal head) ───────────────────────
    # Signs the session cookie. Empty = a random secret per process (sessions end on restart).
    session_secret: str = ""
    session_hours: int = 12
    # Password of the demo users created by `nawi seed users`. Never commit it.
    demo_password: str = ""
    # False only for a quick look without a database: every request acts as the zonal head.
    auth_required: bool = True
    # Server key for the optional Google Geocoding fallback (see `nawi businesses locate`).
    google_geocoding_api_key: str = ""

    @field_validator("database_url")
    @classmethod
    def _psycopg_driver(cls, url: str) -> str:
        """Cloud providers give `postgres://` or `postgresql://`; SQLAlchemy needs psycopg."""
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix) :]
        return url

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
