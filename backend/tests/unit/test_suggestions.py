"""Follow-up chips after an AI answer name what the tools returned."""

from nawi.agent.run import AgentRun
from nawi.agent.suggestions import follow_ups
from nawi.agent.tools import Toolbox
from nawi.schemas import AssistantContext


def _run(demo_repos) -> AgentRun:
    return AgentRun(Toolbox(demo_repos, AssistantContext(branch="Ag. La Esperanza")))


def test_ranking_suggests_explaining_and_comparing_the_top_zones(demo_repos):
    run = _run(demo_repos)
    zones = run.call("find_zones", limit=3)["zones"]
    chips = follow_ups(run)
    assert chips[0] == f"¿Por qué {zones[0]['name']} es la primera?"
    assert chips[1] == f"Compara {zones[0]['name']} con {zones[1]['name']}"
    assert len(chips) <= 3


def test_single_zone_suggests_products_and_margin(demo_repos):
    run = _run(demo_repos)
    zone = run.call("find_zones", query="wichanzao")["zones"][0]
    chips = follow_ups(run)
    assert any(zone["name"] in c and "producto" in c for c in chips)


def test_plan_suggestions_never_offer_to_edit_the_plan(demo_repos):
    run = _run(demo_repos)
    run.call("capture_plan", advisors=2)
    chips = follow_ups(run)
    assert "Arma el plan para 3 asesores" in chips
    assert any("La Esperanza" in c for c in chips)
    assert not any("agrega" in c.lower() for c in chips)


def test_no_tools_gives_generic_starters(demo_repos):
    assert follow_ups(_run(demo_repos))


def test_plan_already_near_the_branch_offers_the_whole_city(demo_repos):
    run = _run(demo_repos)
    run.call("capture_plan", max_minutes=15)
    chips = follow_ups(run)
    assert "Arma el plan con zonas de toda la ciudad" in chips
    assert not any("menos de" in c for c in chips)


def test_comparison_does_not_call_a_zone_the_first(demo_repos):
    run = _run(demo_repos)
    a = run.call("find_zones", query="wichanzao")["zones"][0]
    b = run.call("find_zones", query="alto trujillo")["zones"][0]
    chips = follow_ups(run)
    assert not any("primera" in c or c.startswith("Compara") for c in chips)
    assert any(a["name"] in c and b["name"] in c for c in chips)


def test_answers_are_plain_text():
    from nawi.agent.assistant import plain_text

    text = (
        "Dos zonas:\n- **Sol de Monaco 1**: brecha ~1,492.\n"
        "2. Libertad 3: S/ 377 mil.\nMargen -5 %."
    )
    assert plain_text(text) == (
        "Dos zonas:\nSol de Monaco 1: brecha ~1,492.\nLibertad 3: S/ 377 mil.\nMargen -5 %."
    )


def test_gpt_sees_rules_with_suggestions_and_a_plan_summary(demo_repos):
    from nawi.agent.assistant import for_model

    run = _run(demo_repos)
    card = for_model("find_zones", run.call("find_zones", query="wichanzao"))["zones"][0]
    assert "growth_score" not in card and "product_reasons" not in card
    assert all(p["rule"] for p in card["suggested_products"])
    plan = for_model("capture_plan", run.call("capture_plan"))
    assert "plan" not in plan and plan["plan_summary"]["total_visits"] > 0
    assert run.plan is not None  # the app still gets the full grid
