"""Tools the agent can call (OpenAI function calling).

Data tools go through `nawi.services`, so the assistant applies exactly the same rules as
the map and the ranking. Map tools (`highlight_cells`, `locate_branch`, `open_zone`,
`set_view`) do nothing on the server: they return actions that the frontend applies.
"""

import re
from collections.abc import Callable
from typing import Any

from nawi.repositories import Repositories
from nawi.schemas import (
    MAX_TRAVEL_MINUTES,
    NEAR_BRANCH_MINUTES,
    AssistantContext,
    FocusAction,
    HighlightAction,
    SelectZoneAction,
    SetViewAction,
    Zone,
    ZoneDetail,
    ZoneFilters,
)
from nawi.services import zones as zone_service
from nawi.services.plan import CUSTOMERS_PER_VISIT, MAX_VISITS_PER_ZONE, build_plan
from nawi.services.viewer import Viewer, can_plan, plan_advisors
from nawi.text import normalize

NOT_A_PLANNER = (
    "only the tienda leader builds the weekly plan and hands zones to advisors (Gestión de "
    "asesores)"
)


def plan_basis(customers_per_visit: int, max_visits_per_zone: int) -> str:
    return (
        f"assumptions, editable in the app: about {customers_per_visit} customers per advisor "
        f"visit, up to {max_visits_per_zone} visits per zone, zones in priority order; to "
        "validate with the branch"
    )


# Ñawi does not rank or explain zones by nearby lenders: the model never gets those figures.
HIDDEN_FIELDS = ("competitors",)
HIDDEN_DRIVERS = ("competitor_offices",)


def _row(zone: Zone) -> dict[str, Any]:
    """A zone for the model. "served" is renamed so it is not read as the Caja's customers."""
    data = zone.model_dump()
    data["estimated_already_served_all_lenders"] = data.pop("served")
    for name in HIDDEN_FIELDS:
        data.pop(name, None)
    if "drivers" in data:
        data["drivers"] = [d for d in data["drivers"] if d["feature"] not in HIDDEN_DRIVERS]
    if data.get("economic_activity") is not None:
        data["estimated_businesses"] = data.pop("economic_activity")
    return data


def _card(zone: ZoneDetail) -> dict[str, Any]:
    """A zone card for the model, with what is estimated and what comes from rules."""
    return _row(zone) | {
        "served_is": zone_service.SERVED_IS,
        "products_and_actions_are": zone_service.RULES_SOURCE,
    }


__all__ = ["DEFINITIONS", "Toolbox", "normalize"]

# find_zones(sort_by=...): field and whether the largest value comes first.
SORT_KEYS: dict[str, tuple[str, bool]] = {
    "priority": ("priority", True),
    "gap": ("gap", True),
    "margin": ("annual_margin", True),
    "economic_activity": ("economic_activity", True),  # most businesses first
    "certainty": ("certainty", False),  # least reliable first
}

# find_zones(query=...) returns full zone cards (with drivers) when it finds this many or fewer.
NAMED_DETAIL_LIMIT = 3

_WEIGHT = {
    "type": "number",
    "description": "0 = prioritise growth, 1 = prioritise financial inclusion",
}
_BRANCH = {
    "type": "string",
    "description": (
        "Branch that minutes are measured from. Omit it: the user's own branch is used. "
        "Pass a name only when the user asks about another branch."
    ),
}

DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "find_zones",
            "description": (
                "Prioritised H3 zones for customer acquisition, highest first. Also use it to "
                "look up a zone or district by name: with a query that matches up to "
                f"{NAMED_DETAIL_LIMIT} zones, each zone comes with its full card, including "
                "'drivers' (the features that raise or lower its score) to explain why."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            "Zone name or district, e.g. 'Wichanzao' or 'El Porvenir'. "
                            "Accents and case are ignored."
                        ),
                    },
                    "limit": {"type": "integer", "description": "How many zones", "default": 6},
                    "sort_by": {
                        "type": "string",
                        "enum": list(SORT_KEYS),
                        "description": (
                            "Order of the zones. priority, gap, margin and economic_activity "
                            "(estimated businesses): highest first. certainty: least reliable "
                            "estimate first."
                        ),
                    },
                    "max_minutes": {
                        "type": "number",
                        "description": (
                            "Only zones within this many minutes of the branch (the user's "
                            "own branch unless `branch` is given). At most 150 (2 h 30 min, "
                            "the longest an advisor travels)."
                        ),
                    },
                    "branch": _BRANCH,
                    "only_profitable": {
                        "type": "boolean",
                        "description": (
                            "Hide zones with negative margin. Defaults to true, or to false "
                            "when a query is given so named zones are always found."
                        ),
                    },
                    "inclusion_weight": _WEIGHT,
                    "assigned_only": {
                        "type": "boolean",
                        "description": (
                            "Only zones already handed out today: for an advisor, the zones "
                            "assigned to them (directly or through their team)."
                        ),
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "explain_zone",
            "description": (
                "One zone's card: potential range, gap, margin, access, suggested products, "
                "capture actions and the features that raise or lower its score."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "h3": {"type": "string", "description": "H3 index (or exact name) of the zone"},
                    "branch": _BRANCH,
                },
                "required": ["h3"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "capture_plan",
            "description": (
                "Weekly plan of the tienda: which zones its advisors visit and on which days."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "advisors": {
                        "type": "integer",
                        "description": (
                            "How many advisors. Omit it unless the user gives a number: the "
                            "tienda's real advisors are used."
                        ),
                    },
                    "days": {"type": "integer", "default": 5},
                    "customers_per_visit": {
                        "type": "integer",
                        "description": "Customers one advisor reaches per visit (default 50)",
                    },
                    "max_visits_per_zone": {
                        "type": "integer",
                        "description": "Most visits a zone gets in the week (default 3)",
                    },
                    "max_minutes": {
                        "type": "number",
                        "description": (
                            "Only zones within this many minutes of the branch (at most 150). "
                            "Omit it to use the user's current distance filter; 0 = the whole "
                            "city."
                        ),
                    },
                    "branch": _BRANCH,
                    "inclusion_weight": _WEIGHT,
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "locate_branch",
            "description": "Move the user's map to a branch (default: the user's own branch).",
            "parameters": {
                "type": "object",
                "properties": {"name": {"type": "string", "description": "Branch name"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "highlight_cells",
            "description": "Highlight the given H3 cells on the user's map.",
            "parameters": {
                "type": "object",
                "properties": {"h3": {"type": "array", "items": {"type": "string"}}},
                "required": ["h3"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_zone",
            "description": "Open a zone's card on the user's screen.",
            "parameters": {
                "type": "object",
                "properties": {"h3": {"type": "string"}},
                "required": ["h3"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_view",
            "description": (
                "Change the user's sidebar so the screen matches what you say: the priority "
                "weight slider, the map layer, or the near-branch filter. Call it when the "
                "user asks to prioritise growth or inclusion, to see another layer, or to "
                "turn the near-branch filter on or off. Pass only what changes."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "inclusion_weight": _WEIGHT,
                    "layer": {
                        "type": "string",
                        "enum": ["priority", "gap", "margin", "economic_activity"],
                        "description": "Map layer to colour the zones by",
                    },
                    "near_branch": {
                        "type": "boolean",
                        "description": (
                            f"Only zones within {NEAR_BRANCH_MINUTES} minutes of the branch"
                        ),
                    },
                },
            },
        },
    },
]


def definitions_for(viewer: Viewer | None) -> list[dict[str, Any]]:
    """The tools this user's assistant gets: only a tienda leader plans the week."""
    return [d for d in DEFINITIONS if can_plan(viewer) or d["function"]["name"] != "capture_plan"]


def as_fraction(weight: float) -> float:
    """The model sometimes sends 60 (percent) instead of 0.6: accept both."""
    return weight / 100 if 1 < weight <= 100 else weight


def _compact(text: str) -> str:
    """Name without accents, case, spaces or punctuation: "Wichanzao/N-3" == "wichanzao n3"."""
    return re.sub(r"[^a-z0-9]", "", normalize(text))


def _cap_minutes(minutes: float | None) -> float | None:
    """The model may ask for more than an advisor ever travels: cap it instead of failing."""
    if minutes is None or minutes <= 0:
        return None
    return min(minutes, MAX_TRAVEL_MINUTES)


class Toolbox:
    """Binds tool implementations to repositories and to what the user is looking at."""

    def __init__(
        self,
        repos: Repositories,
        context: AssistantContext | None = None,
        viewer: Viewer | None = None,
    ) -> None:
        self.repos = repos
        self.context = context or AssistantContext()
        self.viewer = viewer
        self.handlers: dict[str, Callable[..., Any]] = {
            "find_zones": self.find_zones,
            "explain_zone": self.explain_zone,
            "capture_plan": self.capture_plan,
            "locate_branch": self.locate_branch,
            "highlight_cells": self.highlight_cells,
            "open_zone": self.open_zone,
            "set_view": self.set_view,
        }

    def _weight(self, inclusion_weight: float | None) -> float:
        if inclusion_weight is None:
            return self.context.inclusion_weight
        return as_fraction(inclusion_weight)

    def _branch(self, branch: str | None) -> str | None:
        return branch or self.context.branch

    def _assignees(self) -> dict[str, str]:
        return self.viewer.assignees if self.viewer else {}

    def _with_assignee(self, row: dict[str, Any]) -> dict[str, Any]:
        """Who has the zone, already worded in Spanish so the answer can copy it as is."""
        if self.viewer is None:
            return row
        who = self._assignees().get(row["h3"])
        if self.viewer.is_advisor:
            if who:
                row["assignment"] = "asignada a ti"
        else:
            row["assignment"] = f"asignada a {who}" if who else "sin asignar"
        return row

    def find_zones(
        self,
        query: str | None = None,
        limit: int = 6,
        sort_by: str = "priority",
        max_minutes: float | None = None,
        only_profitable: bool | None = None,
        inclusion_weight: float | None = None,
        branch: str | None = None,
        assigned_only: bool = False,
    ) -> dict[str, Any]:
        if sort_by not in SORT_KEYS:
            raise ValueError(f"sort_by must be one of {', '.join(SORT_KEYS)}")
        if only_profitable is None:
            # A zone asked for by name must be found even if it is not profitable.
            only_profitable = query is None
        filters = ZoneFilters(
            query=query or None,
            branch=self._branch(branch),
            max_minutes=_cap_minutes(max_minutes),
            only_profitable=only_profitable,
            inclusion_weight=self._weight(inclusion_weight),
        )
        ZoneFilters(limit=limit)  # validate the limit like the API does
        result = zone_service.list_zones(self.repos.zones, filters)
        found = result.zones
        if query:
            # "Laredo 2" means that zone, not also Laredo 22, 26 and 29.
            exact = [z for z in found if normalize(z.name) == normalize(query)]
            found = exact or found
        advisor = self.viewer is not None and self.viewer.is_advisor
        if assigned_only or (advisor and not query):
            # An advisor works the zones their leader handed them: lists are always theirs.
            mine = self._assignees()
            found = [z for z in found if z.h3 in mine]
        field, descending = SORT_KEYS[sort_by]
        missing = float("-inf") if descending else float("inf")

        def key(z: Zone) -> float:
            value = getattr(z, field)
            return missing if value is None else value

        zones = sorted(found, key=key, reverse=descending)[:limit]
        summary = result.summary.model_copy(
            update={"shown": len(zones), "total_gap": sum(z.gap for z in zones)}
        )
        payload = [_row(z) for z in zones]
        if query and len(zones) <= NAMED_DETAIL_LIMIT:
            # A zone asked for by name usually comes with "why?": send its full card (drivers,
            # products, capture actions) so the answer can explain it even if the model
            # does not call explain_zone afterwards.
            weight = filters.inclusion_weight
            payload = [
                _card(detail)
                if (
                    detail := zone_service.get_zone(
                        self.repos.zones, z.h3, weight, filters.branch, self.repos.catalog.all()
                    )
                )
                else _row(z)
                for z in zones
            ]
        out = {
            "synthetic": result.synthetic,
            "minutes_from": filters.branch,
            "served_is": zone_service.SERVED_IS,
            "summary": summary.model_dump(),
            "zones": [self._with_assignee(z) for z in payload],
        }
        if (assigned_only or (advisor and not query)) and not zones:
            out["note"] = "no zones are handed out to this user today"
        return out

    def _resolve(self, ref: str) -> str | None:
        """An h3 index, or a zone name the model passed instead (e.g. "Wichanzao N-3")."""
        if self.repos.zones.get(ref) is not None:
            return ref
        wanted = _compact(ref)
        records = self.repos.zones.records()
        exact = [r.h3 for r in records if _compact(r.name) == wanted]
        partial = [r.h3 for r in records if wanted and wanted in _compact(r.name)]
        matches = exact or partial
        return matches[0] if len(matches) == 1 else None

    def explain_zone(
        self, h3: str, inclusion_weight: float | None = None, branch: str | None = None
    ) -> dict[str, Any]:
        resolved = self._resolve(h3)
        zone = resolved and zone_service.get_zone(
            self.repos.zones,
            resolved,
            self._weight(inclusion_weight),
            self._branch(branch),
            self.repos.catalog.all(),
        )
        if not zone:
            return {"error": f"zone {h3} not found: look it up with find_zones(query=...)"}
        return {
            "synthetic": self.repos.zones.synthetic,
            "minutes_from": self._branch(branch),
            "zone": self._with_assignee(_card(zone)),
        }

    def capture_plan(
        self,
        advisors: int | None = None,
        days: int = 5,
        max_minutes: float | None = None,
        inclusion_weight: float | None = None,
        branch: str | None = None,
        customers_per_visit: int = CUSTOMERS_PER_VISIT,
        max_visits_per_zone: int = MAX_VISITS_PER_ZONE,
    ) -> dict[str, Any]:
        if not 5 <= customers_per_visit <= 500 or not 1 <= max_visits_per_zone <= 6:
            raise ValueError("customers_per_visit must be 5-500 and max_visits_per_zone 1-6")
        # The plan follows what the user sees: their distance filter unless told otherwise.
        if max_minutes is None:
            max_minutes = self.context.max_minutes
        elif max_minutes <= 0:
            max_minutes = None  # whole city
        if not can_plan(self.viewer):
            return {"error": NOT_A_PLANNER}
        branch = self._branch(branch)
        asked = advisors is not None
        filters = ZoneFilters(
            max_minutes=_cap_minutes(max_minutes),
            inclusion_weight=self._weight(inclusion_weight),
            branch=branch,
        )
        plan = build_plan(
            self.repos.zones,
            filters,
            advisors=plan_advisors(self.viewer, branch, advisors),
            days=days,
            customers_per_visit=customers_per_visit,
            max_visits_per_zone=max_visits_per_zone,
            assignees=self._assignees(),
        )
        source = "as the user asked" if asked else "the tienda's advisors"
        return {
            "synthetic": self.repos.zones.synthetic,
            "plan": plan.model_dump(),
            "plan_basis": plan_basis(customers_per_visit, max_visits_per_zone),
            "plan_for": f"{plan.advisors} advisors ({source}); assigned_to says who already "
            "has each zone",
        }

    def locate_branch(self, name: str | None = None) -> dict[str, Any]:
        wanted = normalize(name or self.context.branch or "")
        branches = self.repos.branches.all()
        match = next((b for b in branches if wanted and wanted in normalize(b.name)), None)
        match = match or next((b for b in branches if b.is_pilot), None)
        if match is None:
            return {"error": "no branches available"}
        return FocusAction(lat=match.lat, lng=match.lng, zoom=13, label=match.name).model_dump()

    def highlight_cells(self, h3: list[str]) -> dict[str, Any]:
        return HighlightAction(h3=h3).model_dump()

    def open_zone(self, h3: str) -> dict[str, Any]:
        resolved = self._resolve(h3)
        if resolved is None:
            return {"error": f"zone {h3} not found: look it up with find_zones(query=...)"}
        return SelectZoneAction(h3=resolved).model_dump()

    def set_view(
        self,
        inclusion_weight: float | None = None,
        layer: str | None = None,
        near_branch: bool | None = None,
    ) -> dict[str, Any]:
        if inclusion_weight is None and layer is None and near_branch is None:
            return {"error": "set_view needs inclusion_weight, layer or near_branch"}
        if inclusion_weight is not None:
            inclusion_weight = as_fraction(inclusion_weight)
        action = SetViewAction(  # validates the weight range and the layer name
            inclusion_weight=inclusion_weight, layer=layer, near_branch=near_branch
        )
        # Later tool calls in the same answer see the new view, like the user's next request.
        update: dict[str, Any] = {}
        if inclusion_weight is not None:
            update["inclusion_weight"] = inclusion_weight
        if layer is not None:
            update["layer"] = layer
        if near_branch is not None:
            update["max_minutes"] = NEAR_BRANCH_MINUTES if near_branch else None
        self.context = self.context.model_copy(update=update)
        return action.model_dump()

    def find_zone_by_name(self, text: str) -> list[dict[str, Any]]:
        """Zones whose name appears in `text` (used by the demo agent), in text order."""
        haystack = normalize(text)
        records = self.repos.zones.records()
        hits = []
        for r in records:
            name = normalize(r.name)
            # Match the full name or its first word(s), e.g. "Wichanzao" or "Alto Trujillo".
            words = name.split()
            for size in range(len(words), 0, -1):
                key = " ".join(words[:size])
                if len(key) >= 5 and key in haystack:
                    hits.append((haystack.index(key), r.model_dump()))
                    break
        return [r for _, r in sorted(hits, key=lambda hit: hit[0])]

    def call(self, name: str, arguments: dict[str, Any]) -> Any:
        if name not in self.handlers:
            return {"error": f"unknown tool {name}"}
        try:
            return self.handlers[name](**arguments)
        except (TypeError, ValueError) as exc:  # bad arguments from the model
            return {"error": str(exc)}
