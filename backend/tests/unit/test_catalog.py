"""The catalogue decides which products and actions each zone gets, and says why."""

from nawi.demo.synthetic import zone_records
from nawi.repositories.demo import DemoZoneRepository
from nawi.schemas import CatalogItemIn, Criterion, ZoneExtras
from nawi.services.catalog import (
    DEFAULT_CATALOG,
    DEFAULT_PRODUCTS,
    PRODUCT_NAMES,
    recommend,
)
from nawi.services.zones import get_zone

repo = DemoZoneRepository()


def _item(name, kind="product", criteria=(), priority=50, active=True, action=None):
    return CatalogItemIn(
        kind=kind,
        name=name,
        action=action,
        criteria=list(criteria),
        priority=priority,
        active=active,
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
    assert len(DEFAULT_CATALOG) == 5
    # Only the Caja's own products, and no criterion on nearby lenders.
    products = [i.name for i in DEFAULT_CATALOG if i.kind == "product"]
    assert products and set(products) <= PRODUCT_NAMES
    assert not any(c.field == "competitors" for i in DEFAULT_CATALOG for c in i.criteria)


def test_catalog_api_creates_updates_and_deletes(client):
    listed = client.get("/api/catalog").json()
    assert listed["persistent"] is False
    products = {i["name"] for i in listed["items"] if i["kind"] == "product"}
    assert products == set(DEFAULT_PRODUCTS)
    actions = [i for i in listed["items"] if i["kind"] == "action"]
    assert actions and not any(c["field"] == "competitors" for a in actions for c in a["criteria"])
    assert {f["field"] for f in listed["fields"]} >= {"businesses", "inclusion"}

    body = {
        "kind": "product",
        "name": "Facilito",
        "criteria": [{"field": "population", "op": ">=", "value": 1}],
        "priority": 95,
    }
    created = client.post("/api/catalog", json=body)
    assert created.status_code == 201
    item_id = created.json()["id"]
    assert client.post("/api/catalog", json=body).status_code == 409  # duplicate name

    h3 = client.get("/api/zones").json()["zones"][0]["h3"]
    zone = client.get(f"/api/zones/{h3}").json()["zone"]
    assert zone["suggested_products"][0] == "Facilito"
    assert "habitantes" in zone["product_reasons"]["Facilito"]

    updated = client.put(f"/api/catalog/{item_id}", json=body | {"active": False})
    assert updated.status_code == 200
    zone = client.get(f"/api/zones/{h3}").json()["zone"]
    assert "Facilito" not in zone["suggested_products"]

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


def test_the_caja_defines_its_capture_actions(client):
    """Actions have free names (the Caja writes them); products must be the Caja's."""
    action = {
        "kind": "action",
        "name": "Feria de crédito en el mercado",
        "criteria": [{"field": "businesses", "op": ">=", "value": 1}],
        "priority": 99,
    }
    created = client.post("/api/catalog", json=action)
    assert created.status_code == 201
    item_id = created.json()["id"]
    h3 = client.get("/api/zones").json()["zones"][0]["h3"]
    zone = client.get(f"/api/zones/{h3}").json()["zone"]
    assert zone["capture_actions"][0] == "Feria de crédito en el mercado"

    renamed = client.put(f"/api/catalog/{item_id}", json=action | {"name": "Feria vecinal"})
    assert renamed.status_code == 200 and renamed.json()["name"] == "Feria vecinal"
    assert client.post("/api/catalog", json=action | {"name": "  "}).status_code == 422
    nearby = action | {"criteria": [{"field": "competitors", "op": ">=", "value": 1}]}
    assert client.post("/api/catalog", json=nearby).status_code == 422
    assert client.delete(f"/api/catalog/{item_id}").status_code == 204


def test_a_product_brings_its_capture_action():
    """One criterion: the zones, the product and (optionally) how to capture there."""
    record, extras = _zone(businesses=300)
    many = [Criterion(field="businesses", op=">=", value=250)]
    catalog = [
        _item("Capital", criteria=many, priority=90, action="Barrido por cuadras"),
        _item("Seguro", priority=80),  # no action: optional
        _item("Feria", kind="action", priority=70),  # an action without a product
        _item("Lejos", criteria=[Criterion(field="businesses", op=">=", value=10**6)],
              action="Nunca"),
    ]  # fmt: skip
    products, actions, _, why = recommend(catalog, record, extras, certainty=0.7)
    assert products == ["Capital", "Seguro"]
    assert actions == ["Barrido por cuadras", "Feria"]
    assert why["Barrido por cuadras"] == "para Capital: 300 negocios (criterio: ≥ 250)"
    # An action alone never keeps an action field; blank actions are none.
    assert _item("Feria", kind="action", action="x").action is None
    assert _item("Capital", action="  ").action is None


def test_catalog_api_saves_the_product_action(client):
    body = {
        "kind": "product",
        "name": "Facilito",
        "action": "Visita a ferias del mercado",
        "criteria": [{"field": "population", "op": ">=", "value": 1}],
        "priority": 100,
    }
    created = client.post("/api/catalog", json=body)
    assert created.status_code == 201 and created.json()["action"] == body["action"]
    h3 = client.get("/api/zones").json()["zones"][0]["h3"]
    zone = client.get(f"/api/zones/{h3}").json()["zone"]
    assert zone["capture_actions"][0] == "Visita a ferias del mercado"
    cleared = client.put(f"/api/catalog/{created.json()['id']}", json=body | {"action": None})
    assert cleared.status_code == 200 and cleared.json()["action"] is None
    assert client.delete(f"/api/catalog/{created.json()['id']}").status_code == 204
