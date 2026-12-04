"""Follow-up questions after an AI answer, built from what the tools returned.

They name the zones the user just saw, so every chip is a question the assistant can answer
with its tools. Only questions it can act on: the weekly plan is generated, not edited, so
there is no "add this zone to the plan".
"""

from typing import Any

from nawi.agent.run import AgentRun
from nawi.schemas import NEAR_BRANCH_MINUTES

MAX_SUGGESTIONS = 3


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


def _plan_suggestions(plan: dict[str, Any], branch: str | None, nearby: bool) -> list[str]:
    items = plan.get("items", [])
    out = []
    if items:
        first = items[0]
        out.append(f"¿Por qué {first['name']} tiene {first['visits']} visitas en el plan?")
    advisors = plan.get("advisors", 2)
    out.append(f"Arma el plan para {advisors + 1} asesores")
    if nearby:  # already limited to nearby zones: offer the wider plan
        out.append("Arma el plan con zonas de toda la ciudad")
    else:
        near = f"de {branch}" if branch else "de mi tienda"
        out.append(f"Arma el plan solo con zonas a menos de {NEAR_BRANCH_MINUTES} min {near}")
    return out


def _single_zone_suggestions(zone: dict[str, Any]) -> list[str]:
    name = zone["name"]
    if not zone.get("is_profitable", True):
        return [
            f"¿Por qué {name} no es rentable?",
            "¿Qué zonas rentables hay cerca de mi tienda?",
            "Arma el plan de captación de la semana",
        ]
    return [
        f"¿Qué producto ofrecer en {name}?",
        f"¿Cuánto margen dejaría {name} si capto la mitad de la brecha?",
        "Arma el plan de captación de la semana",
    ]


def _ranking_suggestions(zones: list[dict[str, Any]]) -> list[str]:
    if not zones:
        return ["Arma el plan de captación de la semana"]
    first = zones[0]["name"]
    out = [f"¿Por qué {first} es la primera?"]
    if len(zones) >= 2:
        out.append(f"Compara {first} con {zones[1]['name']}")
    out.append("¿Cuál de estas zonas tiene la estimación menos segura?")
    return out


def _comparison_suggestions(zones: list[dict[str, Any]]) -> list[str]:
    """Zones asked for by name (a comparison): next steps for those zones, not a ranking."""
    a, b = zones[0]["name"], zones[1]["name"]
    best = max(zones[:2], key=lambda z: z.get("annual_margin", 0))["name"]
    return [
        f"¿Qué producto ofrecer en {best}?",
        f"¿Cuál es más segura de estimar, {a} o {b}?",
        "Arma el plan de captación de la semana",
    ]


def _view_suggestions(run: AgentRun) -> list[str]:
    weight = run.toolbox.context.inclusion_weight
    toggle = "Vuelve a priorizar crecimiento" if weight >= 0.5 else "Prioriza inclusión financiera"
    return ["¿Dónde está el mayor margen?", toggle, "Arma el plan de captación de la semana"]


def follow_ups(run: AgentRun) -> list[str]:
    """Up to three follow-up questions for what the user is looking at now."""
    context = run.toolbox.context
    plans = _results(run, "capture_plan")
    zones = _zones_seen(run)
    if plans:
        nearby = plans[-1]["plan"].get("max_minutes") is not None
        out = _plan_suggestions(plans[-1]["plan"], context.branch, nearby)
    elif len(zones) == 1:
        out = _single_zone_suggestions(zones[0])
    elif any(c.name == "find_zones" and not c.arguments.get("query") for c in run.tool_calls):
        out = _ranking_suggestions(zones)
    elif zones:
        out = _comparison_suggestions(zones)
    elif _results(run, "set_view"):
        out = _view_suggestions(run)
    else:
        out = [
            "¿Qué zonas tienen más brecha cerca de mi tienda?",
            "Arma el plan de captación de la semana",
        ]
    return list(dict.fromkeys(out))[:MAX_SUGGESTIONS]
