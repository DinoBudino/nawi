"""Role permissions and portfolio filters against the seeded PostGIS database.

Needs `nawi seed users` and `nawi seed portfolio` (both are in the shared dump).
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select

from nawi.api.deps import current_user
from nawi.api.main import create_app

pytestmark = pytest.mark.db


@pytest.fixture(autouse=True)
def require_pilot_schema():
    """A reachable database may still be on the previous migration."""
    from nawi.db import get_engine

    if not inspect(get_engine()).has_table("users", schema="app"):
        pytest.skip("pilot schema not migrated")


def _as(username: str) -> TestClient:
    from nawi.db import session_scope
    from nawi.db.models import User
    from nawi.services.users import get_user

    with session_scope() as session:
        uid = session.scalar(select(User.id).where(User.username == username))
        if uid is None:
            pytest.skip("demo users not seeded")
        user = get_user(session, uid)
    app = create_app()
    app.dependency_overrides[current_user] = lambda: user
    return TestClient(app)


def test_advisor_sees_only_their_clients():
    advisor = _as("asesor.institucional1")
    me = advisor.get("/api/auth/me")
    assert me.status_code in (200, 401)  # /me reads the cookie itself
    clients = advisor.get("/api/portfolio").json()["clients"]
    assert clients and len({c["advisor_id"] for c in clients}) == 1

    leader = _as("lider.institucional")
    everyone = leader.get("/api/portfolio").json()["clients"]
    other = next(c for c in everyone if c["advisor_id"] != clients[0]["advisor_id"])
    assert advisor.get(f"/api/portfolio/{other['operation']}").status_code == 404
    assert leader.get(f"/api/portfolio/{other['operation']}").status_code == 200


def test_portfolio_filters():
    leader = _as("lider.institucional")
    body = leader.get("/api/portfolio", params={"status": ["judicial", "vencido"]}).json()
    assert body["clients"]
    assert {c["accounting_status"] for c in body["clients"]} <= {"judicial", "vencido"}
    late = leader.get("/api/portfolio", params={"dpd_min": 30}).json()["clients"]
    assert all(c["days_past_due"] >= 30 for c in late)
    picked = sorted({c["product"] for c in leader.get("/api/portfolio").json()["clients"]})[:2]
    by_product = leader.get("/api/portfolio", params={"product": picked}).json()["clients"]
    assert by_product and {c["product"] for c in by_product} <= set(picked)


def test_only_a_branch_leader_assigns_in_their_branch():
    advisor = _as("asesor.institucional1")
    assert advisor.post("/api/assignments", json={"h3": "x", "advisor_id": 1}).status_code in (
        403,
        422,
    )
    other_leader = _as("lider.larco")
    pilot_advisor = _as("lider.institucional").get("/api/assignments").json()
    member = pilot_advisor["teams"][0]["members"][0]["id"]
    zone = pilot_advisor["assignments"][0]["h3"]
    response = other_leader.post(
        "/api/assignments",
        json={"h3": zone, "advisor_id": member, "starts_on": "2027-01-01", "ends_on": "2027-01-07"},
    )
    assert response.status_code == 403


def test_only_zonal_head_can_access_prospects():
    assert _as("asesor.institucional1").get("/api/prospects").status_code == 403
    assert _as("lider.institucional").get("/api/prospects").status_code == 403
    assert _as("jefe.zonal").get("/api/prospects", params={"limit": 1}).json()["total"] > 0


def test_only_the_zonal_head_sees_the_rcc():
    head = _as("jefe.zonal")
    leader = _as("lider.institucional")
    assert head.get("/api/portfolio").status_code == 403
    with_debts = next(
        c
        for c in leader.get("/api/portfolio").json()["clients"]
        if c["accounting_status"] != "cancelado"
    )
    path = f"/api/portfolio/{with_debts['operation']}"
    assert head.get(path).status_code == 403
    assert leader.get(path).json()["rcc"] == []
    prospect = head.get("/api/prospects", params={"limit": 1}).json()["prospects"][0]
    assert head.get(f"/api/prospects/{prospect['dni']}").json()["rcc"]
    assert leader.get(f"/api/prospects/{prospect['dni']}").status_code == 403


def test_catalog_is_not_for_advisors():
    assert _as("asesor.institucional1").get("/api/catalog").status_code == 403
    assert _as("lider.institucional").get("/api/catalog").status_code == 200


def test_zone_businesses():
    head = _as("jefe.zonal")
    from nawi.db import session_scope
    from nawi.db.models import BusinessRegistry

    visible = head.get("/api/zones", params={"only_profitable": False}).json()["zones"]

    with session_scope() as session:
        h3 = session.scalar(
            select(BusinessRegistry.h3).where(BusinessRegistry.h3.in_([z["h3"] for z in visible]))
        )
    if h3 is None:
        pytest.skip("run `nawi businesses locate` first")
    body = head.get(f"/api/zones/{h3}/businesses").json()
    assert body["total"] == len(body["businesses"]) > 0
    assert all(b["owner_name"] is None or b["is_natural_person"] for b in body["businesses"])
    # The list explains the zone card's figure: its parts add up to it.
    if body["estimate"]:
        e = body["estimate"]
        parts = e["located"] + e["approximate"] + e["unplaced"] + e["osm"]
        assert abs(parts - e["estimate"]) <= 1
        assert e["located"] == body["total"] - body["by_level"].get("urbanizacion", 0)
    csv = head.get(f"/api/zones/{h3}/businesses", params={"format": "csv"})
    assert csv.headers["content-type"].startswith("text/csv")


def test_field_businesses_fill_the_gaps_of_public_data():
    from nawi.db import session_scope
    from nawi.db.models import BusinessRegistry

    with session_scope() as session:
        firm = session.scalar(
            select(BusinessRegistry).where(
                BusinessRegistry.h3.is_not(None), BusinessRegistry.is_natural_person.is_(False)
            )
        )
    if firm is None:
        pytest.skip("run `nawi businesses locate` first")
    advisor = _as("asesor.institucional1")
    url = f"/api/zones/{firm.h3}/field-businesses"
    informal = advisor.post(url, json={"name": "Bodega Doña Rosa", "activity": "bodega"})
    assert informal.status_code == 201 and informal.json()["is_formal"] is False
    owner = advisor.post(url, json={"name": firm.name, "ruc": firm.ruc, "owner_name": "Ana Pérez"})
    assert owner.status_code == 201
    try:
        body = advisor.get(f"/api/zones/{firm.h3}/businesses").json()
        assert {f["name"] for f in body["field"]} >= {"Bodega Doña Rosa"}
        listed = next(b for b in body["businesses"] if b["ruc"] == firm.ruc)
        assert (listed["owner_name"], listed["owner_source"]) == ("Ana Pérez", "campo")
        assert _as("jefe.zonal").post(url, json={"name": "X tienda"}).status_code == 403
        assert (
            advisor.post(url, json={"name": "Fuera", "lat": -8.0, "lng": -79.2}).status_code == 422
        )
        other = _as("lider.larco")
        assert (
            other.delete(f"/api/zones/field-businesses/{informal.json()['id']}").status_code == 403
        )
    finally:
        for record in (informal, owner):
            assert (
                advisor.delete(f"/api/zones/field-businesses/{record.json()['id']}").status_code
                == 204
            )


def test_zone_lists_the_unplaced_businesses_of_its_district():
    from nawi.db import session_scope
    from nawi.db.models import BusinessRegistry, Cell

    client = _as("asesor.institucional1")
    visible = client.get("/api/zones", params={"only_profitable": False}).json()["zones"]
    with session_scope() as session:
        lost = session.scalar(
            select(BusinessRegistry).where(
                BusinessRegistry.geocode_level == "sin_ubicar",
                BusinessRegistry.district.in_([z["district"] for z in visible]),
            )
        )
        h3 = lost and session.scalar(
            select(Cell.h3).where(
                Cell.district == lost.district, Cell.h3.in_([z["h3"] for z in visible])
            )
        )
    if lost is None or h3 is None:
        pytest.skip("run `nawi businesses locate` first")
    card = client.get(f"/api/zones/{h3}/businesses").json()
    assert card["district"] == lost.district and card["unplaced_in_district"] > 0
    body = client.get(f"/api/zones/{h3}/unplaced-businesses").json()
    assert body["total"] == card["unplaced_in_district"] == len(body["businesses"])
    assert lost.ruc in {b["ruc"] for b in body["businesses"]}
    assert {b["geocode_level"] for b in body["businesses"]} == {"sin_ubicar"}
    csv = client.get(f"/api/zones/{h3}/unplaced-businesses?format=csv")
    assert csv.headers["content-type"].startswith("text/csv") and lost.ruc in csv.text
    assert client.get("/api/zones/8800000000fffff/unplaced-businesses").status_code == 403
