"""The catalogue decides which products and actions each zone gets, and says why."""

from nawi.demo.synthetic import zone_records
from nawi.repositories.demo import DemoZoneRepository
from nawi.schemas import CatalogItemIn, Criterion, ZoneExtras
from nawi.services.catalog import DEFAULT_CATALOG, recommend
from nawi.services.zones import get_zone

repo = DemoZoneRepository()


def _item(name, kind="product", criteria=(), priority=50, active=True):
    return CatalogItemIn(
        kind=kind, name=name, criteria=list(criteria), priority=priority, active=active
    )


def _zone(businesses=300):
    record = zone_records()[0].model_copy(update={"competitors": 3, "minutes_to_branch": 20})
    return record, ZoneExtras(population=5000, businesses=businesses, drivers=[])


def test_items_apply_when_every_criterion_holds_and_say_why():
    record, extras = _zone(businesses=300)
    catalog = [
        _item("Capital", criteria=[Criterion(field="businesses", op=">=", value=250)]),
        _item(
            "Solo lejos",
            criteria=[
                Criterion(field="businesses", op=">=", value=250),
                Criterion(field="minutes_to_branch", op="<=", value=10),
            ],
        ),
        _item("Seguro"),
    ]
    products, _, reasons, _ = recommend(catalog, record, extras, certainty=0.7)
    assert products == ["Capital", "Seguro"]
    assert reasons["Capital"] == "300 negocios (criterio: ≥ 250)"
    assert reasons["Seguro"] == "se ofrece en todas las zonas"


def test_priority_order_limit_and_inactive_items():
    record, extras = _zone()
    catalog = [_item(f"P{i}", priority=i) for i in range(1, 6)] + [
        _item("Apagado", priority=100, active=False)
    ]
    products, _, _, _ = recommend(catalog, record, extras, certainty=0.7)
    assert products == ["P5", "P4", "P3"]


def test_missing_figures_never_match():
    record, extras = _zone()
    extras = extras.model_copy(update={"businesses": None})
    catalog = [_item("Capital", criteria=[Criterion(field="businesses", op=">=", value=1)])]
    assert recommend(catalog, record, extras, certainty=0.7)[0] == []


def test_zone_card_uses_the_given_catalogue():
    h3 = zone_records()[0].h3
    custom = [_item("Crédito Mujer", criteria=[Criterion(field="population", op=">=", value=1)])]
    detail = get_zone(repo, h3, 0.4, catalog=custom)
    assert detail is not None and detail.suggested_products == ["Crédito Mujer"]
    assert detail.capture_actions == []
    default = get_zone(repo, h3, 0.4)
    assert default is not None and default.suggested_products
    assert len(DEFAULT_CATALOG) == 10


def test_catalog_api_creates_updates_and_deletes(client):
    listed = client.get("/api/catalog").json()
    assert listed["persistent"] is False and listed["items"] == []
    assert {f["field"] for f in listed["fields"]} >= {"businesses", "inclusion"}

    body = {
        "kind": "product",
        "name": "Empodérate Mujer",
        "criteria": [{"field": "population", "op": ">=", "value": 1}],
        "priority": 95,
    }
    created = client.post("/api/catalog", json=body)
    assert created.status_code == 201
    item_id = created.json()["id"]
    assert client.post("/api/catalog", json=body).status_code == 409  # duplicate name

    h3 = client.get("/api/zones").json()["zones"][0]["h3"]
    zone = client.get(f"/api/zones/{h3}").json()["zone"]
    assert zone["suggested_products"][0] == "Empodérate Mujer"
    assert "habitantes" in zone["product_reasons"]["Empodérate Mujer"]

    updated = client.put(f"/api/catalog/{item_id}", json=body | {"active": False})
    assert updated.status_code == 200
    zone = client.get(f"/api/zones/{h3}").json()["zone"]
    assert "Empodérate Mujer" not in zone["suggested_products"]

    assert client.delete(f"/api/catalog/{item_id}").status_code == 204
    assert client.delete(f"/api/catalog/{item_id}").status_code == 404
    bad = client.post(
        "/api/catalog", json=body | {"criteria": [{"field": "x", "op": ">=", "value": 1}]}
    )
    assert bad.status_code == 422
    assert (
        client.post("/api/catalog", json=body | {"name": "Producto inventado"}).status_code == 422
    )
    assert (
        client.post(
            "/api/catalog",
            json=body | {"criteria": [{"field": "competitors", "op": ">=", "value": 2}]},
        ).status_code
        == 422
    )


def test_catalog_reports_coverage_and_previews(client):
    product = client.post(
        "/api/catalog",
        json={
            "kind": "product",
            "name": "Credijoya",
            "criteria": [],
            "priority": 50,
        },
    ).json()
    listed = client.get("/api/catalog").json()
    cov = listed["coverage"][str(product["id"])]
    assert cov["applies"] == cov["total"] > 0  # no criteria: every profitable zone
    assert cov["shown"] <= cov["applies"]

    body = {"kind": "action", "name": "Feria", "criteria": [], "priority": 100}
    preview = client.post("/api/catalog/preview", json=body).json()
    assert preview["applies"] == preview["shown"] == preview["total"]
    none = body | {"criteria": [{"field": "population", "op": ">=", "value": 10**9}]}
    assert client.post("/api/catalog/preview", json=none).json()["applies"] == 0
