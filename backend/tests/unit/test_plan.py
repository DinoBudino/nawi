from nawi.demo.synthetic import zone_records
from nawi.repositories.demo import DemoZoneRepository
from nawi.schemas import ZoneFilters
from nawi.services.plan import build_plan, visits_needed
from nawi.services.zones import get_zone

repo = DemoZoneRepository()


def test_visits_needed_is_bounded():
    assert visits_needed(0, 5) == 1
    assert visits_needed(1000, 5) == 5


def test_plan_respects_capacity_and_priority():
    plan = build_plan(repo, ZoneFilters(), advisors=2, days=5)
    assert plan.total_visits <= 2 * 5
    assert plan.total_visits == sum(i.visits for i in plan.items)
    for day in range(1, 6):
        assert sum(day in i.days for i in plan.items) <= 2
    assert all(len(set(i.days)) == len(i.days) for i in plan.items)


def test_plan_only_includes_profitable_zones():
    profitable = {r.h3 for r in zone_records() if r.is_profitable}
    plan = build_plan(repo, ZoneFilters(), advisors=3, days=5)
    assert {i.h3 for i in plan.items} <= profitable


def test_zone_detail_has_capture_actions():
    for r in zone_records():
        zone = get_zone(repo, r.h3, 0.4)
        assert zone is not None
        assert 1 <= len(zone.capture_actions) <= 3


def test_plan_assumptions_change_the_visits():
    from nawi.repositories.demo import DemoZoneRepository
    from nawi.schemas import ZoneFilters
    from nawi.services.plan import build_plan

    repo, filters = DemoZoneRepository(), ZoneFilters(inclusion_weight=0.4)
    default = build_plan(repo, filters)
    assert (default.customers_per_visit, default.max_visits_per_zone) == (50, 3)
    one_visit = build_plan(repo, filters, max_visits_per_zone=1)
    assert all(i.visits == 1 for i in one_visit.items)
    assert len(one_visit.items) >= len(default.items)  # more zones fit the same week
    big_reach = build_plan(repo, filters, customers_per_visit=500)
    assert big_reach.total_visits <= default.total_visits
    assert big_reach.inclusion_weight == 0.4  # remembers its filters


def test_plan_api_accepts_and_validates_assumptions(client):
    body = client.get("/api/plan?customers_per_visit=100&max_visits_per_zone=2&advisors=3").json()
    assert body["plan"]["customers_per_visit"] == 100 and body["plan"]["advisors"] == 3
    assert all(i["visits"] <= 2 for i in body["plan"]["items"])
    assert client.get("/api/plan?customers_per_visit=1").status_code == 422
    assert client.get("/api/plan?max_visits_per_zone=9").status_code == 422
