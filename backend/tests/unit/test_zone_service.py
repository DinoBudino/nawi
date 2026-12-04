import pytest

from nawi.demo.synthetic import zone_records
from nawi.repositories.demo import DemoZoneRepository
from nawi.schemas import ZoneFilters
from nawi.services.zones import certainty, get_zone, list_zones, priority, unprofitable_reason

repo = DemoZoneRepository()


def test_priority_blends_growth_and_inclusion():
    record = zone_records()[0]
    assert priority(record, 0) == round(record.growth_score, 3)
    assert priority(record, 1) == round(record.inclusion_score, 3)


def test_certainty_is_bounded():
    assert all(0 <= certainty(r) <= 1 for r in zone_records())


def test_zones_sorted_by_priority_and_profitable_by_default():
    zones = list_zones(repo, ZoneFilters()).zones
    assert zones
    assert all(z.is_profitable for z in zones)
    assert [z.priority for z in zones] == sorted((z.priority for z in zones), reverse=True)


def test_inclusion_weight_changes_the_ranking():
    by_growth = list_zones(repo, ZoneFilters(inclusion_weight=0)).zones[0]
    by_inclusion = list_zones(repo, ZoneFilters(inclusion_weight=1)).zones[0]
    assert by_growth.h3 != by_inclusion.h3


def test_filters_and_summary():
    result = list_zones(repo, ZoneFilters(max_minutes=15, only_profitable=False, limit=3))
    assert len(result.zones) <= 3
    assert all(z.minutes_to_branch is not None and z.minutes_to_branch <= 15 for z in result.zones)
    assert result.summary.evaluated == len(zone_records())
    assert result.summary.profitable < result.summary.evaluated  # demo has unprofitable zones
    assert result.summary.total_gap == sum(z.gap for z in result.zones)


def test_zone_detail_has_drivers():
    h3 = zone_records()[0].h3
    zone = get_zone(repo, h3, 0.4)
    assert zone is not None
    assert zone.drivers
    assert get_zone(repo, "nope", 0.4) is None


@pytest.mark.parametrize("weight", [-0.1, 1.1])
def test_filters_reject_invalid_weights(weight):
    with pytest.raises(ValueError):
        ZoneFilters(inclusion_weight=weight)


def test_served_plus_gap_is_potential():
    for r in zone_records():
        assert r.served + r.gap == r.potential_p50


def test_suggested_products():
    for r in zone_records():
        zone = get_zone(repo, r.h3, 0.4)
        assert zone is not None
        assert len(zone.suggested_products) <= 3
        assert len(set(zone.suggested_products)) == len(zone.suggested_products)
    inclusive = max(zone_records(), key=lambda r: r.inclusion_score)
    detail = get_zone(repo, inclusive.h3, 0.4)
    assert detail is not None and "Empodérate Mujer" in detail.suggested_products
    busiest = max(zone_records(), key=lambda r: get_zone(repo, r.h3, 0.4).businesses or 0)
    detail = get_zone(repo, busiest.h3, 0.4)
    assert detail is not None and "Microemprendedor Caja Trujillo" in detail.suggested_products


def test_branch_names_match_with_or_without_prefix():
    from nawi.services.zones import match_branch

    branches = ["Ag. La Esperanza", "Ag. El Porvenir", "Ag. Alto Trujillo"]
    assert match_branch("Ag. La Esperanza", branches) == "Ag. La Esperanza"
    assert match_branch("agencia la esperanza", branches) == "Ag. La Esperanza"
    assert match_branch("porvenir", branches) == "Ag. El Porvenir"
    assert match_branch("Ag. Laredo", branches) is None


def test_minutes_follow_the_users_branch():
    """With minutes to every branch, filters measure from the user's branch, not the nearest."""
    from nawi.services.zones import at_branch

    record = zone_records()[0].model_copy(
        update={"minutes_to_branch": 5.0, "minutes_by_branch": {"Ag. A": 5.0, "Ag. B": 30.0}}
    )

    class Repo(DemoZoneRepository):
        def records(self):
            return [record]

    assert at_branch(record, "Ag. B").minutes_to_branch == 30.0
    assert at_branch(record, None).minutes_to_branch == 5.0
    assert at_branch(record, "Ag. Unknown").minutes_to_branch == 5.0
    near = ZoneFilters(max_minutes=15, only_profitable=False)
    assert len(list_zones(Repo(), near).zones) == 1
    assert list_zones(Repo(), near.model_copy(update={"branch": "Ag. B"})).zones == []
    # Minutes to other branches stay internal.
    assert "minutes_by_branch" not in list_zones(Repo(), near).zones[0].model_dump()


def _unprofitable(**changes):
    base = next(r for r in zone_records() if not r.is_profitable)
    return base.model_copy(update=changes)


def test_unprofitable_reason():
    assert unprofitable_reason(_unprofitable(is_profitable=True)) is None
    assert unprofitable_reason(_unprofitable(gap=0)) == "saturated"
    near = {"Ag. Centro": 12.0, "Ag. Lejos": 80.0}
    assert unprofitable_reason(_unprofitable(gap=900, minutes_by_branch=near)) == "inclusion"
    far = {"Ag. Lejos": 80.0}
    assert unprofitable_reason(_unprofitable(gap=900, minutes_by_branch=far)) is None
    assert unprofitable_reason(_unprofitable(gap=100, minutes_by_branch=near)) is None


def test_unprofitable_zones_stay_out_of_ranking_and_totals():
    result = list_zones(repo, ZoneFilters())
    ranked = {z.h3 for z in result.zones}
    assert all(not z.is_profitable and z.h3 not in ranked for z in result.unprofitable)
    assert result.summary.total_gap == sum(z.gap for z in result.zones)
    not_profitable = result.summary.evaluated - result.summary.profitable
    assert len(result.unprofitable) + result.summary.hidden_unprofitable == not_profitable
