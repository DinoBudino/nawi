"""Products and capture actions the Caja offers, and which zones each one applies to.

The Caja edits this catalogue in Ñawi: each item lists criteria on the zone's figures
(e.g. "negocios >= 250"); an item applies to a zone when every criterion holds. Items
without criteria apply everywhere. They are rules set by the Caja, not model output.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from nawi.schemas import (
    CatalogField,
    CatalogItem,
    CatalogItemIn,
    Criterion,
    CriterionField,
    ZoneExtras,
    ZoneRecord,
)
from nawi.synthetic.products import PRODUCTS

MAX_PRODUCTS = 3
MAX_ACTIONS = 3
PRODUCT_NAMES = set(name for names in PRODUCTS.values() for name in names)


@dataclass(frozen=True)
class FieldSpec:
    label: str  # lower case, used mid-sentence: "813 negocios"
    unit: str
    hint: str
    get: Callable[[ZoneRecord, ZoneExtras], float | None]


def _pct(score: float) -> float:
    return round(score * 100, 1)


FIELDS: dict[CriterionField, FieldSpec] = {
    "businesses": FieldSpec(
        "negocios", "", "Formales (SUNAT) y en OpenStreetMap", lambda r, e: e.businesses
    ),
    "population": FieldSpec("habitantes", "", "Censo 2025", lambda r, e: e.population),
    "gap": FieldSpec("clientes por captar", "", "Brecha de la zona", lambda r, e: r.gap),
    "potential": FieldSpec(
        "clientes potenciales", "", "Potencial estimado", lambda r, e: r.potential_p50
    ),
    "annual_margin": FieldSpec(
        "margen al año", "S/", "Margen ajustado", lambda r, e: r.annual_margin
    ),
    "minutes_to_branch": FieldSpec(
        "minutos a la tienda",
        "min",
        "Desde tu tienda",
        lambda r, e: r.minutes_to_branch,
    ),
    "inclusion": FieldSpec(
        "puntaje de inclusión",
        "%",
        "De 0 a 100: más alto = menos acceso al crédito hoy",
        lambda r, e: _pct(r.inclusion_score),
    ),
    "growth": FieldSpec(
        "puntaje de crecimiento",
        "%",
        "De 0 a 100: más alto = más negocio potencial",
        lambda r, e: _pct(r.growth_score),
    ),
    "income": FieldSpec(
        "ingreso por habitante",
        "S/",
        "Soles al mes por persona, promedio del distrito (PNUD)",
        lambda r, e: e.income_per_capita,
    ),
    "education": FieldSpec(
        "años de educación",
        "",
        "Promedio de la población adulta del distrito (PNUD)",
        lambda r, e: e.years_of_education,
    ),
    "certainty": FieldSpec(
        "certeza",
        "%",
        "De 0 a 100: qué tan firme es el potencial",
        lambda r, e: None,  # filled by the caller from Zone.certainty
    ),
}


def catalog_fields() -> list[CatalogField]:
    return [
        CatalogField(field=f, label=spec.label, unit=spec.unit, hint=spec.hint)
        for f, spec in FIELDS.items()
    ]


def _c(field: CriterionField, op: str, value: float) -> Criterion:
    return Criterion(field=field, op=op, value=value)  # type: ignore[arg-type]


# Starting catalogue: preliminary rules until the Caja edits them in "Criterios". Products are
# only the Caja's own (PRODUCT_NAMES); the criteria are Ñawi's first guess, not the Caja's.
DEFAULT_PRODUCTS = ("Microemprendedor Caja Trujillo", "+Negocios", "Empodérate Mujer")
DEFAULT_CATALOG: list[CatalogItemIn] = [
    CatalogItemIn(
        kind="product",
        name="Microemprendedor Caja Trujillo",
        action="Barrido por cuadras en el corredor comercial",
        description="Crédito para negocios.",
        criteria=[_c("businesses", ">=", 150)],
        priority=90,
    ),
    CatalogItemIn(
        kind="product",
        name="+Negocios",
        action="Alianza con la asociación de comerciantes de la zona",
        description="Crédito para negocios.",
        criteria=[_c("businesses", ">=", 250)],
        priority=80,
    ),
    CatalogItemIn(
        kind="product",
        name="Empodérate Mujer",
        action="Reunión con organizaciones vecinales para crédito grupal",
        description="Crédito para negocios.",
        criteria=[_c("inclusion", ">=", 40)],
        priority=70,
    ),
    # Actions without a product: how to capture, whatever is offered.
    CatalogItemIn(
        kind="action",
        name="Campaña de ahorro diario con recaudadores",
        criteria=[_c("inclusion", ">=", 40)],
        priority=50,
    ),
    CatalogItemIn(
        kind="action",
        name="Punto de atención temporal en el horario de mayor actividad",
        criteria=[_c("minutes_to_branch", ">=", 15)],
        priority=30,
    ),
]


def _format(value: float, unit: str) -> str:
    text = f"{value:,.0f}"
    if unit == "S/":
        return f"S/ {text}"
    return f"{text} {unit}".strip()


def _value(field: CriterionField, record: ZoneRecord, extras: ZoneExtras, certainty: float):
    if field == "certainty":
        return _pct(certainty)
    return FIELDS[field].get(record, extras)


def _describe(field: CriterionField, shown: str) -> str:
    spec = FIELDS[field]
    if spec.unit == "min":
        return f"a {shown} de la tienda"
    if spec.unit in ("%", "S/"):
        return f"{spec.label} {shown}"
    return f"{shown} {spec.label}"


def _reason(item: CatalogItemIn, record: ZoneRecord, extras: ZoneExtras, certainty: float):
    """Why the item applies ("813 negocios (criterio: ≥ 150)"), or None if it does not."""
    if any(c.field == "competitors" for c in item.criteria):
        return None
    if not item.criteria:
        return "se ofrece en todas las zonas"
    parts = []
    for c in item.criteria:
        value = _value(c.field, record, extras, certainty)
        if value is None or not (value >= c.value if c.op == ">=" else value <= c.value):
            return None
        unit = FIELDS[c.field].unit
        sign = "≥" if c.op == ">=" else "≤"
        rule = f"{sign} {_format(c.value, unit)}"
        parts.append(f"{_describe(c.field, _format(value, unit))} (criterio: {rule})")
    return "; ".join(parts)


def recommend(
    items: Sequence[CatalogItem | CatalogItemIn],
    record: ZoneRecord,
    extras: ZoneExtras,
    certainty: float,
) -> tuple[list[str], list[str], dict[str, str], dict[str, str]]:
    """Products and actions that apply to the zone (highest priority first) and why.

    A product's own capture action comes with it, under the same criteria."""
    products: dict[str, str] = {}
    actions: dict[str, str] = {}
    for item in sorted(items, key=lambda i: -i.priority):
        if not item.active:
            continue
        reason = _reason(item, record, extras, certainty)
        if reason is None:
            continue
        if item.kind == "product":
            if len(products) < MAX_PRODUCTS and item.name not in products:
                products[item.name] = reason
                if item.action and len(actions) < MAX_ACTIONS and item.action not in actions:
                    actions[item.action] = f"para {item.name}: {reason}"
        elif len(actions) < MAX_ACTIONS and item.name not in actions:
            actions[item.name] = reason
    return list(products), list(actions), products, actions


def coverage(
    items: Sequence[CatalogItem | CatalogItemIn],
    zones: Sequence[tuple[ZoneRecord, ZoneExtras, float]],
) -> list[tuple[int, int]]:
    """For each item (in order): zones where it applies and zones where it is shown.

    `zones` are (record, extras, certainty); only profitable zones should be passed.
    """
    applies = [0] * len(items)
    shown = [0] * len(items)
    names = {id(item): i for i, item in enumerate(items)}
    for record, extras, certainty in zones:
        for i, item in enumerate(items):
            if item.active and _reason(item, record, extras, certainty) is not None:
                applies[i] += 1
        products, actions, _, _ = recommend(items, record, extras, certainty)
        for item in items:
            if item.active and item.name in (products if item.kind == "product" else actions):
                shown[names[id(item)]] += 1
    return list(zip(applies, shown, strict=True))
