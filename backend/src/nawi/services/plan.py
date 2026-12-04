"""The weekly visit plan.

Rule-based: it turns the ranking into advisor-days. Two assumptions drive it, both editable
in the app and by the assistant: how many customers one advisor reaches in a day in a zone,
and how many visits a zone can get in a week (to spread the week over several zones). To be
validated with the pilot branches.
"""

import math

from nawi.repositories.base import ZoneRepository
from nawi.schemas import (
    CapturePlan,
    PlanItem,
    ZoneFilters,
)
from nawi.services import zones as zone_service

CUSTOMERS_PER_VISIT = 50  # default: rough reach of one advisor-day in a zone
MAX_VISITS_PER_ZONE = 3  # default: spread the week over several zones


def visits_needed(gap: int, max_visits: int, customers_per_visit: int = CUSTOMERS_PER_VISIT) -> int:
    return max(1, min(max_visits, math.ceil(gap / customers_per_visit)))


def build_plan(
    repo: ZoneRepository,
    filters: ZoneFilters,
    advisors: int = 2,
    days: int = 5,
    customers_per_visit: int = CUSTOMERS_PER_VISIT,
    max_visits_per_zone: int = MAX_VISITS_PER_ZONE,
    assignees: dict[str, str] | None = None,
) -> CapturePlan:
    """Spread advisor-visits over the week, highest-priority zones first.

    Each advisor covers one zone per day. Zones that do not fit in the week are left out.
    `assignees` says who already has each zone, so the plan shows it.
    """
    capacity = [advisors] * days
    items: list[PlanItem] = []
    ranked = zone_service.list_zones(repo, filters).zones
    assignees = assignees or {}
    for zone in ranked:
        wanted = visits_needed(
            zone.gap,
            max_visits=min(days, max_visits_per_zone),
            customers_per_visit=customers_per_visit,
        )
        zone_days: list[int] = []
        for day in range(days):
            if len(zone_days) == wanted:
                break
            if capacity[day] > 0:
                capacity[day] -= 1
                zone_days.append(day + 1)
        if not zone_days:
            break
        items.append(
            PlanItem(
                h3=zone.h3,
                name=zone.name,
                district=zone.district,
                gap=zone.gap,
                visits=len(zone_days),
                days=zone_days,
                assigned_to=assignees.get(zone.h3),
            )
        )
    return CapturePlan(
        advisors=advisors,
        days=days,
        total_visits=sum(i.visits for i in items),
        items=items,
        customers_per_visit=customers_per_visit,
        max_visits_per_zone=max_visits_per_zone,
        inclusion_weight=filters.inclusion_weight,
        max_minutes=filters.max_minutes,
        branch=filters.branch,
    )
