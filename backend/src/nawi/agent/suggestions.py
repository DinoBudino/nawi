"""Follow-up questions after an AI answer, built from what the tools returned.

They name the zones the user just saw, so every chip is a question the assistant can answer
with its tools. Only questions it can act on: the weekly plan is generated, not edited, so
there is no "add this zone to the plan".
"""

from typing import Any

from nawi.agent.run import AgentRun
from nawi.schemas import NEAR_BRANCH_MINUTES

MAX_SUGGESTIONS = 3


MY_ZONES = "¿Cuáles son mis zonas asignadas?"
SEDE_ACTIVITY = "Zonas con más actividad económica de la sede"


def fit_to_role(run: AgentRun, suggestions: list[str]) -> list[str]:
    """Only questions this user's role can act on.

    Advisors receive their zones from the leader and the zonal head oversees the tiendas:
    neither builds a plan, and only the leader's world is "mi tienda" plus the whole map.
    """
    viewer = run.toolbox.viewer
    if viewer is None or viewer.role == "lider":
        return suggestions
    out = []
    for chip in suggestions:
        text = chip.lower()
        if viewer.is_advisor and ("plan" in text or "mi tienda" in text or "15 min" in text):
            chip = MY_ZONES
        elif not viewer.is_advisor and "plan" in text:
            chip = SEDE_ACTIVITY
        elif not viewer.is_advisor:
            chip = chip.replace("cerca de mi tienda", "en la sede").replace(
                "de mi tienda", "de la sede"
            )
        out.append(chip)
    return list(dict.fromkeys(out))


def _results(run: AgentRun, tool: str) -> list[dict[str, Any]]:
    return [
        r
        for c, r in zip(run.tool_calls, run.results, strict=True)
        if c.name == tool and isinstance(r, dict) and "error" not in r
    ]


def _zones_seen(run: AgentRun) -> list[dict[str, Any]]:
    """Zones the answer was about, in the order they came back (no duplicates)."""
    seen: dict[str, dict[str, Any]] = {}
    for c, r in zip(run.tool_calls, run.results, strict=True):
        if not isinstance(r, dict):
            continue
        if c.name == "find_zones":
            for z in r.get("zones", []):
                seen.setdefault(z["h3"], z)
        elif c.name == "explain_zone" and "zone" in r:
            seen.setdefault(r["zone"]["h3"], r["zone"])
    return list(seen.values())


def _near(run: AgentRun) -> str:
    """Where "nearby" is for this user: their tienda, or the sede for the zonal head."""
    viewer = run.toolbox.viewer
    if viewer is not None and viewer.role == "jefe_zonal":
        branch = run.toolbox.context.branch
        return f"cerca de {branch}" if branch else "en la sede"
    return "cerca de mi tienda"


def _plan_suggestions(plan: dict[str, Any], run: AgentRun, nearby: bool) -> list[str]:
    items = plan.get("items", [])
    viewer = run.toolbox.viewer
    out = []
    if items:
        first = items[0]
        out.append(f"¿Por qué {first['name']} tiene {first['visits']} visitas en el plan?")
    if viewer is not None and viewer.is_advisor:  # their own week: no team-size questions
        out.append("¿Cuáles son mis zonas asignadas?")
        if items:
            out.append(f"¿Qué producto ofrecer en {items[0]['name']}?")
        return out
    advisors = plan.get("advisors", 2)
    out.append(f"Arma el plan para {advisors + 1} asesores")
    if viewer is not None and viewer.role == "lider":
        # The leader's map already holds only the tienda's nearby zones.
        out.append("¿Qué zonas del plan ya tienen asesor asignado?")
    elif viewer is not None and not run.toolbox.context.branch and viewer.advisors_by_branch:
        biggest = max(viewer.advisors_by_branch, key=viewer.advisors_by_branch.__getitem__)
        out.append(f"Arma el plan para la tienda {biggest}")
    elif nearby:  # already limited to nearby zones: offer the wider plan
        out.append("Arma el plan con zonas de toda la ciudad")
    else:
        branch = run.toolbox.context.branch
        near = f"de {branch}" if branch else "de mi tienda"
        out.append(f"Arma el plan solo con zonas a menos de {NEAR_BRANCH_MINUTES} min {near}")
    return out


def _single_zone_suggestions(zone: dict[str, Any], near: str) -> list[str]:
    name = zone["name"]
    if not zone.get("is_profitable", True):
        return [
            f"¿Por qué {name} no es rentable?",
            f"¿Qué zonas rentables hay {near}?",
            "Arma el plan de captación de la semana",
        ]
    return [
        f"¿Qué producto ofrecer en {name}?",
        f"¿Cuánto margen dejaría {name} si capto la mitad de la brecha?",
        "Arma el plan de captación de la semana",
    ]


def _ranking_suggestions(zones: list[dict[str, Any]], by_activity: bool) -> list[str]:
    if not zones:
        return ["Arma el plan de captación de la semana"]
    first = zones[0]["name"]
    out = [f"¿Por qué {first} es la primera?"]
    if len(zones) >= 2:
        out.append(f"Compara {first} con {zones[1]['name']}")
    # Every zone on the map is already a reliable estimate: offer another useful order.
    other_order = (
        "¿Dónde está el mayor margen?" if by_activity else "Ordénalas por actividad económica"
    )
    out.append(other_order)
    return out


def _comparison_suggestions(zones: list[dict[str, Any]]) -> list[str]:
    """Zones asked for by name (a comparison): next steps for those zones, not a ranking."""
    a, b = zones[0]["name"], zones[1]["name"]
    best = max(zones[:2], key=lambda z: z.get("annual_margin", 0))["name"]
    return [
        f"¿Qué producto ofrecer en {best}?",
        f"¿Cuál tiene más actividad económica, {a} o {b}?",
        "Arma el plan de captación de la semana",
    ]


def _view_suggestions(run: AgentRun) -> list[str]:
    weight = run.toolbox.context.inclusion_weight
    toggle = "Vuelve a priorizar crecimiento" if weight >= 0.5 else "Prioriza inclusión financiera"
    return ["¿Dónde está el mayor margen?", toggle, "Arma el plan de captación de la semana"]


def follow_ups(run: AgentRun) -> list[str]:
    """Up to three follow-up questions for what the user is looking at now."""
    plans = _results(run, "capture_plan")
    zones = _zones_seen(run)
    near = _near(run)
    searches = [
        c for c in run.tool_calls if c.name == "find_zones" and not c.arguments.get("query")
    ]
    if plans:
        nearby = plans[-1]["plan"].get("max_minutes") is not None
        out = _plan_suggestions(plans[-1]["plan"], run, nearby)
    elif len(zones) == 1:
        out = _single_zone_suggestions(zones[0], near)
    elif searches:
        by_activity = searches[-1].arguments.get("sort_by") == "economic_activity"
        out = _ranking_suggestions(zones, by_activity)
    elif zones:
        out = _comparison_suggestions(zones)
    elif _results(run, "set_view"):
        out = _view_suggestions(run)
    else:
        out = [
            f"¿Qué zonas tienen más brecha {near}?",
            "Arma el plan de captación de la semana",
        ]
    return fit_to_role(run, list(dict.fromkeys(out)))[:MAX_SUGGESTIONS]
