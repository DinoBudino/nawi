from nawi.agent.evaluate import Outcome, build_cases, run_case, unsupported_numbers
from nawi.agent.run import AgentRun
from nawi.agent.tools import Toolbox
from nawi.config import get_settings


def test_twenty_two_cases_with_unique_ids(demo_repos):
    cases = build_cases(demo_repos)
    assert len(cases) == 22
    assert len({c.id for c in cases}) == 22


def test_grounding_flags_numbers_no_tool_returned(demo_repos):
    run = AgentRun(Toolbox(demo_repos))
    run.call("find_zones", limit=1)
    gap = run.results[0]["zones"][0]["gap"]
    ok = Outcome("ai", f"La brecha es {gap} clientes.", run, "pregunta", 0)
    invented = Outcome("ai", "La morosidad fue 4.37 % en 2025.", run, "pregunta", 0)
    assert unsupported_numbers(ok) == []
    assert unsupported_numbers(invented) == ["2025", "437"]


def test_demo_passes_its_own_core_cases(demo_repos, no_openai_key):
    """The rule-based demo is the floor: it must handle the concept prototype's walk-through."""
    cases = {c.id: c for c in build_cases(demo_repos)}
    for case_id in ("near_branch_search", "explain_top_cold", "more_inclusion"):
        result = run_case(cases[case_id], demo_repos, get_settings())
        assert result.passed, (case_id, result.details)


def test_finish_adds_map_feedback_and_synthetic_note(demo_repos):
    from nawi.agent.assistant import _finish

    run = AgentRun(Toolbox(demo_repos))
    run.call("find_zones", max_minutes=15, limit=2)
    text = _finish(run, "Hay dos zonas cerca.")
    assert {a.action for a in run.actions} == {"highlight", "focus"}
    assert text.endswith("(Datos sintéticos.)")


def test_finish_opens_the_card_of_a_single_named_zone(demo_repos):
    from nawi.agent.assistant import _finish

    run = AgentRun(Toolbox(demo_repos))
    h3 = run.call("find_zones", query="wichanzao")["zones"][0]["h3"]
    _finish(run, "Wichanzao destaca por su densidad de población.")
    assert any(a.action == "select_zone" and a.h3 == h3 for a in run.actions)

    ranking = AgentRun(Toolbox(demo_repos))
    ranking.call("find_zones", limit=3)
    _finish(ranking, "Estas son las zonas.")
    assert all(a.action != "select_zone" for a in ranking.actions)
