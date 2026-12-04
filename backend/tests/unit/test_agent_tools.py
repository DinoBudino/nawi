import pytest

from nawi.agent.tools import DEFINITIONS, Toolbox


def test_every_defined_tool_has_a_handler(demo_repos):
    toolbox = Toolbox(demo_repos)
    assert {d["function"]["name"] for d in DEFINITIONS} == set(toolbox.handlers)


def test_map_tools_return_actions(demo_repos):
    toolbox = Toolbox(demo_repos)
    assert toolbox.locate_branch()["action"] == "focus"
    h3 = toolbox.find_zones(limit=1)["zones"][0]["h3"]
    assert toolbox.open_zone(h3) == {"action": "select_zone", "h3": h3}
    assert "error" in toolbox.open_zone("abc")


def test_zone_tools_accept_a_name_instead_of_h3(demo_repos):
    """GPT sometimes passes the zone's name where an h3 is expected."""
    toolbox = Toolbox(demo_repos)
    h3 = toolbox.find_zones(query="wichanzao")["zones"][0]["h3"]
    assert toolbox.explain_zone("Wichanzao N-3")["zone"]["h3"] == h3
    assert toolbox.open_zone("wichanzao n-3")["h3"] == h3


def test_find_zones_respects_filters(demo_repos):
    result = Toolbox(demo_repos).find_zones(limit=3, max_minutes=12)
    assert result["synthetic"] is True
    assert len(result["zones"]) <= 3
    assert all(z["minutes_to_branch"] <= 12 for z in result["zones"])


def test_explain_zone(demo_repos):
    toolbox = Toolbox(demo_repos)
    h3 = toolbox.find_zones(limit=1)["zones"][0]["h3"]
    assert toolbox.explain_zone(h3)["zone"]["drivers"]
    assert "error" in toolbox.explain_zone("nope")


def test_bad_arguments_return_an_error(demo_repos):
    toolbox = Toolbox(demo_repos)
    assert "error" in toolbox.call("nope", {})
    assert "error" in toolbox.call("find_zones", {"inclusion_weight": 500})
    assert "error" in toolbox.call("find_zones", {"unexpected": 1})


def test_find_zones_by_district_or_name(demo_repos):
    toolbox = Toolbox(demo_repos)
    by_district = toolbox.find_zones(query="esperanza")["zones"]
    assert by_district
    assert all(z["district"] == "La Esperanza" for z in by_district)
    # Accents and case are ignored, and a named zone is found even if it is not profitable.
    named = toolbox.find_zones(query="CENTRO HISTORICO")["zones"]
    assert [z["name"] for z in named] == ["Centro histórico"]
    assert toolbox.find_zones(query="no existe")["zones"] == []


def test_set_view_returns_action_and_updates_context(demo_repos):
    toolbox = Toolbox(demo_repos)
    action = toolbox.set_view(inclusion_weight=0.8, layer="gap", near_branch=False)
    assert action == {
        "action": "set_view",
        "inclusion_weight": 0.8,
        "layer": "gap",
        "near_branch": False,
    }
    assert toolbox.context.inclusion_weight == 0.8
    assert toolbox.context.layer == "gap"
    assert toolbox.context.max_minutes is None
    # Later calls in the same answer default to the new weight.
    assert toolbox.find_zones()["zones"][0]["priority"] == pytest.approx(
        toolbox.find_zones(inclusion_weight=0.8)["zones"][0]["priority"]
    )


def test_set_view_rejects_empty_or_invalid_changes(demo_repos):
    toolbox = Toolbox(demo_repos)
    assert "error" in toolbox.call("set_view", {})
    assert "error" in toolbox.call("set_view", {"layer": "satellite"})
    assert "error" in toolbox.call("set_view", {"inclusion_weight": 150})
    assert toolbox.call("set_view", {"near_branch": True})["near_branch"] is True
    assert toolbox.context.max_minutes == 15


def test_run_accepts_a_tool_argument_called_name(demo_repos):
    """GPT calls locate_branch(name=...): it must not clash with AgentRun.call's own name."""
    from nawi.agent.run import AgentRun

    run = AgentRun(Toolbox(demo_repos))
    result = run.call("locate_branch", name="El Porvenir")
    assert result["label"] == "Ag. El Porvenir"


def test_find_zones_sort_by_certainty_puts_least_reliable_first(demo_repos):
    zones = Toolbox(demo_repos).find_zones(sort_by="certainty", limit=3)["zones"]
    assert [z["certainty"] for z in zones] == sorted(z["certainty"] for z in zones)
    assert "error" in Toolbox(demo_repos).call("find_zones", {"sort_by": "nope"})


def test_find_zones_by_name_includes_the_zone_card(demo_repos):
    zone = Toolbox(demo_repos).find_zones(query="wichanzao")["zones"][0]
    assert zone["drivers"] and zone["suggested_products"]
    # A broad ranking stays light: no cards.
    assert "drivers" not in Toolbox(demo_repos).find_zones(limit=6)["zones"][0]


def test_weights_sent_as_percent_are_converted(demo_repos):
    toolbox = Toolbox(demo_repos)
    assert toolbox.set_view(inclusion_weight=60)["inclusion_weight"] == 0.6
    assert toolbox.find_zones(inclusion_weight=80)["zones"]


def test_zone_cards_say_what_comes_from_rules(demo_repos):
    """The model must not present rule-based suggestions or estimates as facts."""
    toolbox = Toolbox(demo_repos)
    zone = toolbox.find_zones(query="wichanzao")["zones"][0]
    assert "catalogue" in zone["products_and_actions_are"]
    assert set(zone["product_reasons"]) == set(zone["suggested_products"])
    assert set(zone["action_reasons"]) == set(zone["capture_actions"])
    assert "not the Caja" in zone["served_is"]
    assert "served" not in zone and "estimated_already_served_all_lenders" in zone
    assert "assumptions" in toolbox.capture_plan()["plan_basis"]


def test_plan_follows_the_users_distance_filter(demo_repos):
    from nawi.schemas import AssistantContext

    toolbox = Toolbox(demo_repos, AssistantContext(max_minutes=12))
    assert toolbox.capture_plan()["plan"]["max_minutes"] == 12  # what the user sees
    assert toolbox.capture_plan(max_minutes=0)["plan"]["max_minutes"] is None  # whole city
    assert toolbox.capture_plan(max_minutes=20)["plan"]["max_minutes"] == 20


def test_an_exact_zone_name_finds_only_that_zone(demo_repos):
    from nawi.agent.tools import Toolbox

    box = Toolbox(demo_repos)
    zone = demo_repos.zones.records()[0]
    found = box.find_zones(query=zone.name)["zones"]
    assert {z["name"] for z in found} == {zone.name}
    assert found[0].get("drivers")  # a single named zone comes with its explanation
