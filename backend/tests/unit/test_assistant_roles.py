"""The assistant adapts to who asks: an advisor's own zones and plan, a leader's real team,
the zonal head without a tienda; and it never hands the model competition figures."""

from nawi.agent import demo
from nawi.agent.assistant import _no_plan_first, _user_prompt
from nawi.agent.run import AgentRun
from nawi.agent.scope import ADVISOR_NO_PLAN, HEAD_NO_PLAN, REFUSAL
from nawi.agent.suggestions import follow_ups
from nawi.agent.tools import Toolbox, definitions_for
from nawi.schemas import AssistantContext
from nawi.services.viewer import DEFAULT_ADVISORS, Viewer, can_plan, plan_advisors


def _top_h3(repos, n):
    return [z["h3"] for z in Toolbox(repos).find_zones(limit=n)["zones"]]


def _advisor(repos, zones=2):
    mine = _top_h3(repos, 6)[-zones:] if zones else []
    return Viewer(
        role="asesor",
        branch="Ag. Av. Perú",
        advisors_by_branch={"Ag. Av. Perú": 2},
        assignees={h3: "Ana Ruiz" for h3 in mine},
    )


LEADER = Viewer(
    role="lider", branch="Sede Institucional", advisors_by_branch={"Sede Institucional": 6}
)
HEAD = Viewer(
    role="jefe_zonal",
    sede="Sede 2",
    advisors_by_branch={"Sede Institucional": 6, "Ag. Av. Perú": 2},
)


def test_the_model_never_gets_competition_figures(demo_repos):
    toolbox = Toolbox(demo_repos)
    rows = toolbox.find_zones(limit=6)["zones"]
    card = toolbox.explain_zone(rows[0]["h3"])["zone"]
    for zone in [*rows, card]:
        assert "competitors" not in zone
    assert all(d["feature"] != "competitor_offices" for d in card["drivers"])


def test_zones_can_be_ranked_by_economic_activity(demo_repos):
    zones = Toolbox(demo_repos).find_zones(limit=6, sort_by="economic_activity")["zones"]
    counts = [z.get("estimated_businesses", -1) for z in zones]
    assert counts == sorted(counts, reverse=True)
    assert counts[0] > 0


def test_an_advisor_sees_their_assigned_zones(demo_repos):
    viewer = _advisor(demo_repos)
    found = Toolbox(demo_repos, viewer=viewer).find_zones(assigned_only=True)["zones"]
    assert {z["h3"] for z in found} == set(viewer.assigned)
    assert all(z["assignment"] == "asignada a ti" for z in found)


def test_an_advisors_lists_are_always_their_zones(demo_repos):
    viewer = _advisor(demo_repos)
    toolbox = Toolbox(demo_repos, viewer=viewer)
    for sort_by in ("priority", "economic_activity", "gap"):
        found = toolbox.find_zones(sort_by=sort_by)["zones"]
        assert {z["h3"] for z in found} == set(viewer.assigned)


def test_an_advisor_without_zones_is_told_so(demo_repos):
    result = Toolbox(demo_repos, viewer=_advisor(demo_repos, zones=0)).find_zones(
        assigned_only=True
    )
    assert result["zones"] == []
    assert "note" in result


def test_only_the_leader_plans(demo_repos):
    """Advisors receive zones from their leader; the zonal head oversees the tiendas."""
    assert can_plan(LEADER) and can_plan(None)
    for viewer in (_advisor(demo_repos), HEAD):
        assert not can_plan(viewer)
        assert "error" in Toolbox(demo_repos, viewer=viewer).capture_plan()
        names = {d["function"]["name"] for d in definitions_for(viewer)}
        assert "capture_plan" not in names
    assert "capture_plan" in {d["function"]["name"] for d in definitions_for(LEADER)}


def test_a_leaders_plan_uses_the_tiendas_advisors(demo_repos):
    context = AssistantContext(branch="Sede Institucional")
    plan = Toolbox(demo_repos, context, LEADER).capture_plan()["plan"]
    assert plan["advisors"] == 6
    # A number the user gives wins.
    assert Toolbox(demo_repos, context, LEADER).capture_plan(advisors=3)["plan"]["advisors"] == 3


def test_plan_advisors_defaults():
    assert plan_advisors(None, None, None) == DEFAULT_ADVISORS
    assert plan_advisors(LEADER, "Sede Institucional", None) == 6
    assert plan_advisors(LEADER, "Sede Institucional", 3) == 3
    assert plan_advisors(LEADER, "Sede Institucional", 50) == 20


def test_plan_items_say_who_has_the_zone(demo_repos):
    first = _top_h3(demo_repos, 1)[0]
    viewer = Viewer(role="lider", branch="Ag. Av. Perú", assignees={first: "equipo Norte"})
    items = Toolbox(demo_repos, viewer=viewer).capture_plan()["plan"]["items"]
    assert items[0]["h3"] == first
    assert items[0]["assigned_to"] == "equipo Norte"


def test_the_prompt_says_who_is_asking(demo_repos):
    def prompt(viewer):
        return _user_prompt(AgentRun(Toolbox(demo_repos, viewer=viewer)))

    assert prompt(None) == ""
    advisor = prompt(_advisor(demo_repos))
    assert "advisor" in advisor and "do not build plans" in advisor
    assert "6 advisors" in prompt(LEADER)
    assert 'never say "tu tienda"' in prompt(HEAD)


def test_demo_tells_the_zonal_head_about_the_sede_not_their_tienda(demo_repos):
    run = AgentRun(Toolbox(demo_repos, AssistantContext(max_minutes=15), HEAD))
    text, suggestions = demo.respond("Zonas con más brecha a 15 min", run)
    assert "tu tienda" not in text
    assert all("mi tienda" not in s for s in suggestions)


def test_demo_ranks_by_activity_and_skips_competition(demo_repos):
    run = AgentRun(Toolbox(demo_repos))
    text, _ = demo.respond("¿Qué zonas tienen más actividad económica y poca competencia?", run)
    assert run.tool_calls[1].arguments["sort_by"] == "economic_activity"
    assert "negocios estimados" in text.lower()
    assert "competidor" not in text.lower()


def test_demo_advisor_asking_for_a_plan_gets_their_zones(demo_repos):
    run = AgentRun(Toolbox(demo_repos, viewer=_advisor(demo_repos)))
    text, suggestions = demo.respond("Arma mi plan de la semana", run)
    assert run.plan is None
    assert text.startswith(ADVISOR_NO_PLAN)
    assert "Tienes 2 zonas asignadas" in text
    assert not any("plan" in s.lower() for s in suggestions)


def test_suggestions_no_longer_offer_the_least_reliable_zone(demo_repos):
    run = AgentRun(Toolbox(demo_repos))
    run.call("find_zones", limit=4)
    assert not any("menos segura" in s for s in follow_ups(run))
    assert "Ordénalas por actividad económica" in follow_ups(run)


def test_demo_zonal_head_asking_for_a_plan_is_pointed_to_the_leaders(demo_repos):
    run = AgentRun(Toolbox(demo_repos, viewer=HEAD))
    text, suggestions = demo.respond("Arma el plan de captación de la semana", run)
    assert run.plan is None
    assert text.startswith(HEAD_NO_PLAN)
    assert not any("plan" in s.lower() for s in suggestions)


def test_follow_ups_fit_each_role(demo_repos):
    for viewer in (_advisor(demo_repos), HEAD):
        run = AgentRun(Toolbox(demo_repos, viewer=viewer))
        run.call("find_zones", limit=4, query="esperanza")
        for chip in follow_ups(run):
            assert "plan" not in chip.lower()
            assert viewer.is_advisor or "mi tienda" not in chip


def test_competition_questions_are_detected():
    from nawi.agent.assistant import asks_about_competition

    assert asks_about_competition("¿Qué zonas tienen poca competencia?")
    assert asks_about_competition("Zonas sin otros bancos cerca")
    assert not asks_about_competition("Arma el plan de la semana")


def test_finish_cleans_a_doubled_assignment(demo_repos):
    from nawi.agent.assistant import _finish

    run = AgentRun(Toolbox(demo_repos))
    text = _finish(run, "Trujillo 1: brecha de ~780 clientes, asignado a sin asignar")
    assert "asignado a sin asignar" not in text
    assert "sin asignar" in text


def test_a_plan_request_from_a_non_leader_is_never_declined(demo_repos):
    """GPT once answered an advisor's "arma mi plan" with the off-topic refusal."""
    advisor = AgentRun(Toolbox(demo_repos, viewer=_advisor(demo_repos)))
    fixed = _no_plan_first("Arma mi plan de la semana", advisor, f"{REFUSAL}. ¿Algo más?")
    assert fixed.startswith(ADVISOR_NO_PLAN) and REFUSAL not in fixed
    head = AgentRun(Toolbox(demo_repos, viewer=Viewer(role="jefe_zonal")))
    assert _no_plan_first("Arma el plan", head, "Claro.").startswith(HEAD_NO_PLAN)
    # A leader's answer, or an advisor's answer that is not about a plan, is left alone.
    leader = AgentRun(Toolbox(demo_repos, viewer=Viewer(role="lider", branch="X")))
    assert _no_plan_first("Arma el plan", leader, "Plan listo.") == "Plan listo."
    assert _no_plan_first("¿Cuáles son mis zonas?", advisor, "Tus zonas.") == "Tus zonas."
    # GPT already said who plans: nothing is repeated.
    said = "El líder de cada tienda arma su plan."
    assert _no_plan_first("Arma el plan", head, said) == said
    # Said without the leader: that sentence gives way to the fixed one.
    own = "Cada tienda construye su plan en Gestión de asesores. Puedo comparar zonas."
    assert _no_plan_first("Arma el plan", head, own) == f"{HEAD_NO_PLAN} Puedo comparar zonas."


def test_team_names_are_not_doubled():
    from nawi.services.viewer import _team_label

    assert _team_label("Equipo A") == "Equipo A"
    assert _team_label("Norte") == "equipo Norte"


def test_rules_reach_the_model_unambiguous():
    """GPT read "538 negocios (criterio: ≥ 150)" as "criterio: 538 negocios"."""
    from nawi.agent.assistant import _rule

    assert _rule("538 negocios (criterio: ≥ 150)") == (
        "la zona tiene 538 negocios; el criterio pide ≥ 150"
    )
    assert _rule("se ofrece en todas las zonas") == "se ofrece en todas las zonas"


def test_the_zonal_head_is_never_told_about_their_zones():
    from nawi.agent.assistant import _not_your_zones

    text = _not_your_zones("Tus zonas asignadas son: A. Revisa tus zonas.")
    assert text == ("Las zonas ya asignadas en la sede son: A. Revisa las zonas de la sede.")
