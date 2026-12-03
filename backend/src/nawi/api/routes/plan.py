from typing import Annotated

from fastapi import APIRouter, Query

from nawi.api.deps import ReposDep
from nawi.schemas import MAX_TRAVEL_MINUTES, PlanResponse, ZoneFilters
from nawi.services.plan import build_plan

router = APIRouter(prefix="/plan", tags=["plan"])


@router.get("")
def weekly_plan(
    repos: ReposDep,
    inclusion_weight: Annotated[float, Query(ge=0, le=1)] = 0.4,
    max_minutes: Annotated[float | None, Query(gt=0, le=MAX_TRAVEL_MINUTES)] = None,
    advisors: Annotated[int, Query(ge=1, le=20)] = 2,
    days: Annotated[int, Query(ge=1, le=6)] = 5,
    branch: Annotated[str | None, Query(max_length=80)] = None,
    customers_per_visit: Annotated[int, Query(ge=5, le=500)] = 50,
    max_visits_per_zone: Annotated[int, Query(ge=1, le=6)] = 3,
) -> PlanResponse:
    """Weekly capture plan: which zones to visit, how often and on which days."""
    filters = ZoneFilters(inclusion_weight=inclusion_weight, max_minutes=max_minutes, branch=branch)
    plan = build_plan(
        repos.zones,
        filters,
        advisors=advisors,
        days=days,
        customers_per_visit=customers_per_visit,
        max_visits_per_zone=max_visits_per_zone,
    )
    return PlanResponse(source=repos.zones.source, synthetic=repos.zones.synthetic, plan=plan)
