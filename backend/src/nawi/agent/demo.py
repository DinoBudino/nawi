"""Demo agent: answers typical questions without an LLM, using the same tools.

It lets the team (and the jury) try the assistant without an OpenAI key. It recognises a
few intents with simple rules; other questions about zones fall back to a zone search, and
anything off topic is declined (see `scope`).
"""

import re
from typing import Any

from nawi.agent import scope
from nawi.agent.run import AgentRun
from nawi.agent.suggestions import fit_to_role
from nawi.agent.tools import normalize
from nawi.services.viewer import can_plan

DRIVER_TEXT = {
    "population_density": "alta densidad de población",
    "unbanked_businesses": "muchos negocios sin crédito formal",
    "competitor_offices": "poca oferta financiera cercana",
    "minutes_to_branch": "buen acceso desde la tienda",
    "delinquency_rate": "mora de la zona",
    "built_up_growth": "crecimiento urbano reciente",
    "income_per_capita": "ingresos por habitante altos",
    "years_of_education": "más años de educación",
    "formal_businesses": "muchos negocios formales",
}
DRIVER_AGAINST = {
    "competitor_offices": "mucha competencia cerca",
    "minutes_to_branch": "lejanía de la tienda",
    "delinquency_rate": "mora de la zona",
    "unbanked_businesses": "pocos negocios sin crédito",
    "population_density": "baja densidad de población",
    "built_up_growth": "poco crecimiento urbano",
    "income_per_capita": "ingresos por habitante bajos",
    "years_of_education": "menos años de educación",
    "formal_businesses": "pocos negocios formales",
}
UNCERTAIN = 0.4
PLAN_SUGGESTION = "Arma el plan de captación de la semana"
ACTIVITY_WORDS = ("actividad", "negocio", "comercio", "comercial")
MINE_WORDS = ("mis zonas", "asignad", "mi zona")


def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " y " + items[-1]


def _soles(value: int) -> str:
    sign = "+" if value >= 0 else "−"
    return f"{sign}S/ {abs(value) // 1000} mil"


def _synthetic_note(run: AgentRun) -> str:
    return " (Datos sintéticos.)" if run.toolbox.repos.zones.synthetic else ""


def respond(message: str, run: AgentRun) -> tuple[str, list[str]]:
    """Answer `message`, calling tools through `run`. Returns (answer, suggestions)."""
    answer, suggestions = _respond(message, run)
    return answer, fit_to_role(run, suggestions)


def _respond(message: str, run: AgentRun) -> tuple[str, list[str]]:
    text = normalize(message)
    named = run.toolbox.find_zone_by_name(message)

    if not scope.in_scope(message, names_a_zone=bool(named)):
        if scope.is_greeting(message) and not any(w in text for w in scope.OFF_LIMITS):
            role = run.toolbox.viewer.role if run.toolbox.viewer else None
            return scope.help_for(role), [scope.REFUSAL_SUGGESTION, _plan_or_zones(run)]
        return scope.decline(message), [scope.REFUSAL_SUGGESTION]
    if scope.asks_for_plan(text):
        return _plan(run, text)
    if "compar" in text and len(named) >= 2:
        return _compare(run, named[0], named[1])
    if named and any(k in text for k in ("por que", "explica", "ficha", "detalle")):
        return _explain(run, named[0])
    return _search(run, text)


def _within(run: AgentRun, max_minutes: float | None) -> str:
    if not max_minutes:
        return ""
    viewer, branch = run.toolbox.viewer, run.toolbox.context.branch
    if viewer is not None and viewer.role == "jefe_zonal":
        place = f"de {branch}" if branch else "de su tienda más cercana"
    else:
        place = "de tu tienda"
    return f" a ≤ {max_minutes:g} min {place}"


def _search(run: AgentRun, text: str) -> tuple[str, list[str]]:
    ctx = run.toolbox.context
    viewer = run.toolbox.viewer
    minutes_match = re.search(r"(\d{1,3})\s*min", text)
    max_minutes = float(minutes_match.group(1)) if minutes_match else ctx.max_minutes
    weight = ctx.inclusion_weight
    if "inclusion" in text:
        weight = max(weight, 0.8)
    elif "crecimiento" in text:
        weight = min(weight, 0.2)
    by_activity = any(w in text for w in ACTIVITY_WORDS)
    competition = "competen" in text
    mine = viewer is not None and viewer.is_advisor and any(w in text for w in MINE_WORDS)

    run.call("locate_branch")
    found = run.call(
        "find_zones",
        limit=6,
        max_minutes=None if mine else max_minutes,
        inclusion_weight=weight,
        sort_by="economic_activity" if by_activity else "gap" if competition else "priority",
        assigned_only=mine,
    )
    zones: list[dict[str, Any]] = found["zones"]
    within = "" if mine else _within(run, max_minutes)
    if mine and not zones:
        return (
            "Aún no tienes zonas asignadas: tu líder las asigna en Gestión de asesores.",
            ["Zonas con más actividad económica cerca de mi tienda", PLAN_SUGGESTION],
        )
    if not zones:
        return f"No encontré zonas rentables{within}. Prueba ampliar el tiempo de acceso.", []

    run.call("highlight_cells", h3=[z["h3"] for z in zones])
    top = zones[0]
    detail = run.call("explain_zone", h3=top["h3"])["zone"]
    first = zones[:3]
    gap = sum(z["gap"] for z in first)
    reasons = [DRIVER_TEXT[d["feature"]] for d in detail["drivers"] if d["contribution"] > 0][:2]

    if mine:
        head = f"Tienes {len(zones)} zonas asignadas (resaltadas en el mapa). "
    elif by_activity:
        head = f"Estas son las {len(zones)} zonas con más actividad económica{within}. "
    else:
        head = f"Encontré {len(zones)} zonas rentables{within} (resaltadas en el mapa). "
    answer = (
        f"{head}Las {len(first)} primeras —{_join([z['name'] for z in first])}— suman "
        f"~{gap} clientes potenciales no atendidos."
    )
    if by_activity:
        counts = [
            f"{z['name']} ~{z['estimated_businesses']}"
            for z in first
            if z.get("estimated_businesses") is not None
        ]
        if counts:
            answer += f" Negocios estimados: {_join(counts)}."
    if competition:
        answer = f"{scope.NO_COMPETITION} {answer}"
    if reasons:
        answer += f"\n\nPor qué destaca {top['name']}: {_join(reasons)}."
    if weight != ctx.inclusion_weight:
        run.call("set_view", inclusion_weight=weight)  # move the slider to match the answer
    if weight >= 0.6:
        answer += " Ordené dando más peso a la inclusión financiera."
    uncertain = [z["name"] for z in zones if z["certainty"] < UNCERTAIN]
    if uncertain:
        answer += f"\n\nOjo: {_join(uncertain)} tiene un rango de confianza amplio (pocos datos)."
    answer += _synthetic_note(run)

    suggestions = [f"¿Por qué {top['name']} es prioritaria?", PLAN_SUGGESTION]
    if len(zones) >= 2:
        suggestions.append(f"Compara {zones[0]['name']} con {zones[-1]['name']}")
    return answer, suggestions


def _explain(run: AgentRun, zone: dict[str, Any]) -> tuple[str, list[str]]:
    detail = run.call("explain_zone", h3=zone["h3"])["zone"]
    run.call("open_zone", h3=zone["h3"])
    run.call("highlight_cells", h3=[zone["h3"]])

    up = [DRIVER_TEXT[d["feature"]] for d in detail["drivers"] if d["contribution"] > 0][:3]
    down = [DRIVER_AGAINST[d["feature"]] for d in detail["drivers"] if d["contribution"] < 0][:2]
    access = (
        f", ~{detail['minutes_to_branch']:g} min de la tienda"
        if detail["minutes_to_branch"]
        else ""
    )
    head = f"{detail['name']} ({detail['district']}{access})"
    if detail["is_profitable"]:
        answer = (
            f"{head} tiene una brecha de ~{detail['gap']} clientes y un margen esperado de "
            f"{_soles(detail['annual_margin'])} al año."
        )
    else:
        answer = (
            f"{head} no es prioritaria: el margen esperado es {_soles(detail['annual_margin'])} "
            f"al año, porque la zona ya está bien atendida."
        )
    if up:
        answer += f"\n\nLo que más la impulsa: {_join(up)}."
    if down:
        answer += f" En contra: {_join(down)}."
    certainty = "estimación sólida" if detail["certainty"] >= UNCERTAIN else "pocos datos"
    answer += (
        f"\n\nRango de confianza: {detail['potential_p10']}–{detail['potential_p90']} clientes "
        f"potenciales ({certainty})."
    )
    if detail["suggested_products"]:
        product = detail["suggested_products"][0].lower()
        answer += f" Producto sugerido (según los criterios): {product}."
    answer += _synthetic_note(run)
    return answer, [PLAN_SUGGESTION, "Zonas a ≤ 15 min de mi tienda con alta brecha"]


def _compare(run: AgentRun, a: dict[str, Any], b: dict[str, Any]) -> tuple[str, list[str]]:
    za = run.call("explain_zone", h3=a["h3"])["zone"]
    zb = run.call("explain_zone", h3=b["h3"])["zone"]
    run.call("highlight_cells", h3=[a["h3"], b["h3"]])

    def line(z: dict[str, Any]) -> str:
        return (
            f"• {z['name']}: brecha ~{z['gap']}, margen {_soles(z['annual_margin'])}/año, "
            f"crecimiento {z['growth_score']:.2f}, inclusión {z['inclusion_score']:.2f}."
        )

    first, second = sorted([za, zb], key=lambda z: z["priority"], reverse=True)
    weight = round(run.toolbox.context.inclusion_weight * 100)
    answer = (
        f"{line(za)}\n{line(zb)}\n\nCon el peso actual ({weight} % inclusión), "
        f"{first['name']} va primero."
    )
    if second["inclusion_score"] > first["inclusion_score"]:
        answer += f" Si priorizas inclusión, {second['name']} gana terreno."
    answer += _synthetic_note(run)
    return answer, [f"¿Por qué {first['name']} es prioritaria?", PLAN_SUGGESTION]


def _plan_or_zones(run: AgentRun) -> str:
    """The next step to suggest: the plan for a leader, their zones for anyone else."""
    if can_plan(run.toolbox.viewer):
        return PLAN_SUGGESTION
    if run.toolbox.viewer.is_advisor:
        return "¿Cuáles son mis zonas asignadas?"
    return "Zonas con más actividad económica de la sede"


def _plan(run: AgentRun, text: str = "") -> tuple[str, list[str]]:
    viewer = run.toolbox.viewer
    if not can_plan(viewer):
        # Advisors receive zones from their leader; the zonal head oversees the tiendas.
        if viewer is not None and viewer.is_advisor:
            answer, suggestions = _search(run, "mis zonas")
            return f"{scope.ADVISOR_NO_PLAN} {answer}", suggestions
        offer = "Puedo mostrarte y comparar las zonas de la sede."
        return f"{scope.HEAD_NO_PLAN} {offer}", ["Zonas con más actividad económica de la sede"]
    result = run.call("capture_plan", max_minutes=run.toolbox.context.max_minutes)
    plan = result["plan"]
    items = plan["items"]
    if not items:
        return "No hay zonas rentables para planificar con los filtros actuales.", []
    run.call("highlight_cells", h3=[i["h3"] for i in items])

    monday = [i["name"] for i in items if 1 in i["days"]]
    answer = (
        f"Plan sugerido para {plan['advisors']} asesores en {plan['days']} días: "
        f"{plan['total_visits']} visitas en {len(items)} zonas, de mayor a menor prioridad "
        f"(detalle por día en la tabla)."
    )
    if monday:
        answer += f"\n\nEl lunes empiezan por {_join(monday)}."
    answer += _synthetic_note(run)
    return answer, [f"¿Por qué {items[0]['name']} es prioritaria?"]
