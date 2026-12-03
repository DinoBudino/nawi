"""Deployment options: password, serving the built frontend, read-only catalogue."""

import base64

import pytest
from fastapi.testclient import TestClient

from nawi.api.deps import GUEST, current_user, get_repositories
from nawi.api.main import create_app
from nawi.config import Settings, get_settings


@pytest.fixture
def make_client(monkeypatch, demo_repos, tmp_path):
    def make(**env) -> TestClient:
        for key, value in env.items():
            monkeypatch.setenv(key.upper(), str(value))
        get_settings.cache_clear()
        app = create_app()
        app.dependency_overrides[get_repositories] = lambda: demo_repos
        app.dependency_overrides[current_user] = lambda: GUEST
        return TestClient(app)

    yield make
    get_settings.cache_clear()


def _basic(user: str, password: str) -> dict[str, str]:
    token = base64.b64encode(f"{user}:{password}".encode()).decode()
    return {"Authorization": f"Basic {token}"}


def test_password_protects_everything_but_health(make_client):
    client = make_client(app_password="secreto")
    assert client.get("/api/health").status_code == 200
    denied = client.get("/api/zones")
    assert denied.status_code == 401 and "Basic" in denied.headers["www-authenticate"]
    assert client.get("/api/zones", headers=_basic("nawi", "otra")).status_code == 401
    assert client.get("/api/zones", headers=_basic("nawi", "secreto")).status_code == 200


def test_serves_the_built_frontend(make_client, tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html>nawi</html>")
    (tmp_path / "assets" / "app.js").write_text("console.log(1)")
    client = make_client(static_dir=tmp_path)
    assert client.get("/").text == "<html>nawi</html>"
    assert client.get("/zona/123").text == "<html>nawi</html>"  # app routes fall back to index
    assert client.get("/assets/app.js").text == "console.log(1)"
    assert client.get("/api/zones").status_code == 200
    assert client.get("/api/missing").status_code == 404
    assert client.get("/../.env").text == "<html>nawi</html>"  # never outside the folder


def test_read_only_catalogue(make_client):
    client = make_client(catalog_read_only="true")
    listed = client.get("/api/catalog").json()
    assert listed["read_only"] is True
    body = {"kind": "product", "name": "Nuevo", "criteria": [], "priority": 50}
    assert client.post("/api/catalog", json=body).status_code == 403
    assert client.post("/api/catalog/preview", json=body).status_code == 200  # still allowed


@pytest.mark.parametrize("url", ["postgres://u:p@h:5432/db", "postgresql://u:p@h:5432/db"])
def test_cloud_database_urls_use_psycopg(url):
    assert Settings(database_url=url).database_url == "postgresql+psycopg://u:p@h:5432/db"
