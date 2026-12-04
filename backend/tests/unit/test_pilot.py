"""Sign-in, role scope, the synthetic portfolio and the travel-time cap."""

from datetime import date
from decimal import Decimal

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from nawi.api.main import create_app
from nawi.auth.scope import Scope
from nawi.auth.security import create_token, hash_password, read_token, verify_password
from nawi.config import get_settings
from nawi.geo.branches import PILOT_BRANCH, SEDE_2, TRUJILLO_BRANCHES
from nawi.schemas import UserOut
from nawi.services.zones import RELIABLE_CERTAINTY, SCOPE_MINUTES
from nawi.synthetic.portfolio import LEDGER, Advisor, generate


def _user(role: str, branch: str | None = PILOT_BRANCH, uid: int = 7) -> UserOut:
    return UserOut(
        id=uid,
        username=f"{role}.test",
        full_name="Persona de prueba",
        role=role,
        role_label=role,
        branch=branch,
        sede=SEDE_2,
    )


# ── security ────────────────────────────────────────────────────────────────
def test_password_hash_round_trip():
    hashed = hash_password("una-clave-larga")
    assert hashed != "una-clave-larga"
    assert verify_password("una-clave-larga", hashed)
    assert not verify_password("otra-clave", hashed)


def test_token_round_trip_and_tampering():
    settings = get_settings()
    token = create_token(42, settings)
    assert read_token(token, settings) == 42
    assert read_token(token[:-2] + ("aa" if token[-2:] != "aa" else "bb"), settings) is None
    assert read_token("not-a-token", settings) is None


def test_routes_need_a_session():
    client = TestClient(create_app())
    assert client.get("/api/zones").status_code == 401
    assert client.get("/api/portfolio").status_code == 401
    assert client.get("/api/health").status_code == 200


# ── scope by role ───────────────────────────────────────────────────────────
def test_scope_by_role():
    sede2 = {b.name for b in TRUJILLO_BRANCHES if b.sede == SEDE_2}
    assert len(sede2) == 7 and PILOT_BRANCH in sede2

    advisor = Scope(_user("asesor"))
    assert advisor.branches() == {PILOT_BRANCH}
    assert advisor.only_advisor() == 7

    leader = Scope(_user("lider"))
    assert leader.branches() == {PILOT_BRANCH}
    assert leader.only_advisor() is None
    assert not leader.can_see_branch("Ag. Óvalo Larco")

    head = Scope(_user("jefe_zonal", branch=None))
    assert head.branches() == sede2
    assert head.only_advisor() is None


def test_only_leaders_assign(client):
    from nawi.api.deps import current_user

    client.app.dependency_overrides[current_user] = lambda: _user("asesor")
    response = client.post("/api/assignments", json={"h3": "888f53aee5fffff", "advisor_id": 7})
    assert response.status_code in (403, 503)  # 503 only when no database is running


# ── travel time ─────────────────────────────────────────────────────────────
def test_zonal_head_cannot_read_assignments(client):
    from nawi.api.deps import current_user

    client.app.dependency_overrides[current_user] = lambda: _user("jefe_zonal", branch=None)
    assert client.get("/api/assignments").status_code == 403


def test_travel_time_caps_at_two_and_a_half_hours(client):
    assert client.get("/api/zones", params={"max_minutes": 150}).status_code == 200
    assert client.get("/api/zones", params={"max_minutes": 151}).status_code == 422
    assert client.get("/api/plan", params={"max_minutes": 151}).status_code == 422


# ── synthetic portfolio ─────────────────────────────────────────────────────
@pytest.fixture
def cells() -> pd.DataFrame:
    rng = np.random.default_rng(0)
    pilot = next(b for b in TRUJILLO_BRANCHES if b.name == PILOT_BRANCH)
    sede2 = [b.name for b in TRUJILLO_BRANCHES if b.sede == SEDE_2]
    rows = []
    for i in range(80):
        minutes = {name: float(rng.uniform(3, 40)) for name in sede2}
        minutes[PILOT_BRANCH] = float(rng.uniform(3, 30))
        rows.append(
            {
                "h3": f"888f53a{i:08x}"[:15],
                "lat": pilot.lat + rng.normal(0, 0.01),
                "lng": pilot.lng + rng.normal(0, 0.01),
                "population": int(rng.integers(500, 6000)),
                "served": int(rng.integers(100, 2000)),
                "gap": int(rng.integers(100, 3000)),
                "is_profitable": bool(rng.random() < 0.7),
                "certainty": float(rng.uniform(0.3, 1)),
                "nearest_branch": PILOT_BRANCH,
                "sede2": True,
                "pilot_minutes": minutes[PILOT_BRANCH],
                "minutes_by_branch": minutes,
                "zone_name": f"Zona {i}",
            }
        )
    return pd.DataFrame(rows)


@pytest.fixture
def advisors() -> list[Advisor]:
    people, uid = [], 100
    for branch in (b.name for b in TRUJILLO_BRANCHES if b.sede == SEDE_2):
        for _ in range(6 if branch == PILOT_BRANCH else 2):
            uid += 1
            people.append(Advisor(uid, f"asesor.{uid}", branch, leader_id=1, team_id=1))
    return people


def test_portfolio_is_deterministic_and_consistent(cells, advisors):
    as_of = date(2026, 12, 3)
    first = generate(cells, advisors, 13_465.0, as_of, seed=42)
    again = generate(cells, advisors, 13_465.0, as_of, seed=42)
    assert [c["dni"] for c in first.clients] == [c["dni"] for c in again.clients]

    assert 100 <= len(first.clients) <= 150
    operations = [c["operation"] for c in first.clients]
    assert len(set(operations)) == len(operations)
    assert all(len(op) == 6 and op.isdigit() for op in operations)
    for c in first.clients:
        assert len(c["dni"]) == 8 and c["dni"].isdigit()
        assert c["branch"] == PILOT_BRANCH and c["sede"] == SEDE_2
        buckets = sum(
            Decimal(str(c[k]))
            for k in (
                "balance_current",
                "balance_overdue",
                "balance_judicial",
                "balance_refinanced",
            )
        )
        assert abs(Decimal(str(c["balance"])) - buckets) <= Decimal("0.05")
        if c["accounting_status"] in LEDGER:
            assert c["ledger_account"] == LEDGER[c["accounting_status"]]
        if c["accounting_status"] == "cancelado":
            assert c["cancelled_on"] is not None and Decimal(str(c["balance"])) == 0

    clients = {c["dni"] for c in first.clients}
    assert clients <= {d["dni"] for d in first.debtors}  # every client is in the RCC
    assert all(a["is_synthetic"] for a in first.activities)


def test_seeded_assignments_are_zones_the_tienda_can_see(cells, advisors):
    """A leader hands out only zones on their map: reliable and <= 15 min from the tienda."""
    data = generate(cells, advisors, 13_465.0, date(2026, 12, 3), seed=42)
    by_h3 = cells.set_index("h3")
    assert data.assignments
    for a in data.assignments:
        zone = by_h3.loc[a["h3"]]
        assert zone["minutes_by_branch"][a["branch"]] <= SCOPE_MINUTES
        assert zone["certainty"] >= RELIABLE_CERTAINTY


def test_seed_hands_one_zone_to_one_team_and_leaves_the_rest_free(cells, advisors):
    """The demo starts almost empty: one team, one zone, a real period and its own progress,
    made of activities with its clients and with the businesses of its zone."""
    as_of = date(2026, 12, 3)
    if not any(a.team_id for a in advisors if a.branch == PILOT_BRANCH):
        pytest.skip("fixture has no pilot team")
    businesses = pd.DataFrame({"ruc": [f"20{i:09d}" for i in range(len(cells))], "h3": cells["h3"]})
    data = generate(cells, advisors, 13_465.0, as_of, seed=42, businesses=businesses)
    (only,) = data.assignments
    assert only["team_id"] is not None and only["advisor_id"] is None
    assert only["starts_on"] <= as_of <= only["ends_on"] < date(2027, 12, 31)
    team = {a.id for a in advisors if a.branch == PILOT_BRANCH and a.team_id == only["team_id"]}
    assert data.activities and {a["advisor_id"] for a in data.activities} <= team
    zone_rucs = set(businesses.loc[businesses["h3"] == only["h3"], "ruc"])
    on_businesses = [a for a in data.activities if a["ruc"]]
    assert on_businesses and all(a["dni"] is None for a in on_businesses)
    assert {a["ruc"] for a in on_businesses} <= zone_rucs
    assert {a["h3"] for a in on_businesses} == {only["h3"]}
    clients = {c["dni"] for c in data.clients}
    assert {a["dni"] for a in data.activities if a["dni"]} <= clients  # no RCC prospects
