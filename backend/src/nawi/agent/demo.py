"""Demo agent: answers typical questions without an LLM, using the same tools.

It lets the team (and the jury) try the assistant without an OpenAI key. It recognises a
few intents with simple rules; other questions about zones fall back to a zone search, and
anything off topic is declined (see `scope`).
"""

import re
from typing import Any

from nawi.agent import scope
from nawi.agent.run import AgentRun
from nawi.agent.tools import normalize

DRIVER_TEXT = {
    "population_density": "alta densidad de población",
    "unbanked_businesses": "muchos negocios sin crédito formal",
    "competitor_offices": "poca oferta financiera cercana",
    "minutes_to_branch": "buen acceso desde la agencia",
    "delinquency_rate": "mora de la zona",
    "built_up_growth": "crecimiento urbano reciente",
    "income_per_capita": "ingresos por habitante altos",
    "years_of_education": "más años de educación",
    "formal_businesses": "muchos negocios formales",
}
DRIVER_AGAINST = {
    "competitor_offices": "mucha competencia cerca",
    "minutes_to_branch": "lejanía de la agencia",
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


def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " y " + items[-1]


def _soles(value: int) -> str:
    sign = "+" if value >= 0 else "−"
    return f"{sign}S/ {abs(value) // 1000} mil"


def _synthetic_note(run: AgentRun) -> str:
    return " (Datos sintéticos.)" if run.toolbox.repos.zones.synthetic else ""


def respond(message: str, run: AgentRun) -> tuple[str, list[str]]:
    """Answer `message`, calling tools through `run`. Returns (answer, suggestions)."""
    text = normalize(message)
    named = run.toolbox.find_zone_by_name(message)

    if not scope.in_scope(message, names_a_zone=bool(named)):
        if scope.is_greeting(message) and not any(w in text for w in scope.OFF_LIMITS):
            return scope.HELP, [scope.REFUSAL_SUGGESTION, PLAN_SUGGESTION]
        return scope.decline(message), [scope.REFUSAL_SUGGESTION]
    if "plan" in text or "semana" in text or "visitas" in text:
        return _plan(run)
    if "compar" in text and len(named) >= 2:
        return _compare(run, named[0], named[1])
    if named and any(k in text for k in ("por que", "explica", "ficha", "detalle")):
        return _explain(run, named[0])
    return _search(run, text)


def _search(run: AgentRun, text: str) -> tuple[str, list[str]]:
    ctx = run.toolbox.context
    minutes_match = re.search(r"(\d{1,3})\s*min", text)
    max_minutes = float(minutes_match.group(1)) if minutes_match else ctx.max_minutes
    weight = ctx.inclusion_weight
    if "inclusion" in text:
        weight = max(weight, 0.8)
    elif "crecimiento" in text:
        weight = min(weight, 0.2)

    run.call("locate_branch")
    found = run.call("find_zones", limit=6, max_minutes=max_minutes, inclusion_weight=weight)
    zones: list[dict[str, Any]] = found["zones"]
    within = f" a ≤ {max_minutes:g} min de tu agencia" if max_minutes else ""
    if not zones:
        return f"No encontré zonas rentables{within}. Prueba ampliar el tiempo de acceso.", []

    run.call("highlight_cells", h3=[z["h3"] for z in zones])
    top = zones[0]
    detail = run.call("explain_zone", h3=top["h3"])["zone"]
    first = zones[:3]
    gap = sum(z["gap"] for z in first)
    reasons = [DRIVER_TEXT[d["feature"]] for d in detail["drivers"] if d["contribution"] > 0][:2]

    answer = (
        f"Encontré {len(zones)} zonas rentables{within} (resaltadas en el mapa). "
        f"Las {len(first)} primeras —{_join([z['name'] for z in first])}— suman "
        f"~{gap} clientes potenciales no atendidos."
    )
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
        f", ~{detail['minutes_to_branch']:g} min de la agencia"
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
        answer += f" Producto sugerido (según el catálogo): {product}."
    answer += _synthetic_note(run)
    return answer, [PLAN_SUGGESTION, "Zonas a ≤ 15 min de mi agencia con alta brecha"]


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


def _plan(run: AgentRun) -> tuple[str, list[str]]:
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
