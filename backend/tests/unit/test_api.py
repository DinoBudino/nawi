def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_zones_are_flagged_synthetic(client):
    body = client.get("/api/zones").json()
    assert body["source"] == "demo"
    assert body["synthetic"] is True
    assert body["zones"]
    assert all(z["is_profitable"] for z in body["zones"])
    assert body["summary"]["shown"] == len(body["zones"])


def test_zones_filters_are_validated(client):
    assert client.get("/api/zones", params={"inclusion_weight": 2}).status_code == 422
    assert client.get("/api/zones", params={"max_minutes": 15}).status_code == 200


def test_ranking_pages_follow_filters_and_order(client):
    ranked = client.get("/api/zones").json()["zones"]
    request = {"filters": {"only_profitable": True}, "page_size": 2}
    first = client.post("/api/zones/ranking", json=request).json()
    second = client.post("/api/zones/ranking", json={**request, "offset": 2}).json()
    assert first["total"] == len(ranked)
    assert [z["h3"] for z in first["zones"] + second["zones"]] == [z["h3"] for z in ranked[:4]]

    district = ranked[0]["district"]
    allowed = [z["h3"] for z in ranked if z["district"] == district][:2]
    filtered = client.post(
        "/api/zones/ranking",
        json={**request, "district": district, "allowed_h3": allowed},
    ).json()
    assert filtered["total"] == len(allowed)
    assert {z["h3"] for z in filtered["zones"]} == set(allowed)
    assert client.post("/api/zones/ranking", json={**request, "page_size": 0}).status_code == 422


def test_zone_detail_and_404(client):
    h3 = client.get("/api/zones").json()["zones"][0]["h3"]
    body = client.get(f"/api/zones/{h3}").json()
    assert body["zone"]["h3"] == h3
    assert body["zone"]["drivers"]
    assert client.get("/api/zones/does-not-exist").status_code == 404


def test_branches(client):
    body = client.get("/api/branches").json()
    assert body["synthetic"] is True
    assert sum(b["is_pilot"] for b in body["branches"]) >= 1


def test_assistant_demo_mode(client, no_openai_key):
    body = client.post(
        "/api/assistant",
        json={"message": "zonas prioritarias", "context": {"branch": "Ag. La Esperanza"}},
    ).json()
    assert body["mode"] == "demo"
    assert {a["action"] for a in body["actions"]} == {"focus", "highlight"}
    assert body["elapsed_ms"] >= 0


def test_assistant_rejects_empty_message(client):
    assert client.post("/api/assistant", json={"message": ""}).status_code == 422


def test_plan_endpoint(client):
    body = client.get("/api/plan", params={"advisors": 2, "days": 5}).json()
    assert body["synthetic"] is True
    assert body["plan"]["total_visits"] <= 10


def test_zones_query_by_district(client):
    body = client.get("/api/zones", params={"query": "porvenir"}).json()
    assert body["zones"]
    assert all("Porvenir" in z["district"] for z in body["zones"])
    assert client.get("/api/zones", params={"query": ""}).status_code == 422


def test_assistant_returns_set_view_action(client, no_openai_key):
    body = client.post(
        "/api/assistant",
        json={"message": "prioriza la inclusión financiera", "context": {"inclusion_weight": 0.4}},
    ).json()
    assert any(a["action"] == "set_view" for a in body["actions"])
