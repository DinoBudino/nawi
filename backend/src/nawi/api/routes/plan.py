from typing import Annotated

from fastapi import APIRouter, Query

from nawi.api.deps import ReposDep, ScopeDep, require_role
from nawi.schemas import MAX_TRAVEL_MINUTES, PlanResponse, ZoneFilters
from nawi.services.plan import build_plan
from nawi.services.viewer import plan_advisors, viewer_for

router = APIRouter(prefix="/plan", tags=["plan"])


# Advisors receive zones from their leader; they do not plan the tienda's week.
@router.get("", dependencies=[require_role("lider", "jefe_zonal")])
def weekly_plan(
    repos: ReposDep,
    scope: ScopeDep,
    inclusion_weight: Annotated[float, Query(ge=0, le=1)] = 0,
    max_minutes: Annotated[float | None, Query(gt=0, le=MAX_TRAVEL_MINUTES)] = None,
    advisors: Annotated[int | None, Query(ge=1, le=20)] = None,
    days: Annotated[int, Query(ge=1, le=6)] = 5,
    branch: Annotated[str | None, Query(max_length=80)] = None,
    customers_per_visit: Annotated[int, Query(ge=5, le=500)] = 50,
    max_visits_per_zone: Annotated[int, Query(ge=1, le=6)] = 3,
) -> PlanResponse:
    """Weekly capture plan: which zones to visit, how often and on which days.

    Without `advisors` it uses the tienda's real number of advisors.
    """
    viewer = viewer_for(scope)
    filters = ZoneFilters(inclusion_weight=inclusion_weight, max_minutes=max_minutes, branch=branch)
    plan = build_plan(
        repos.zones,
        filters,
        advisors=plan_advisors(viewer, branch or viewer.branch, advisors),
        days=days,
        customers_per_visit=customers_per_visit,
        max_visits_per_zone=max_visits_per_zone,
        assignees=viewer.assignees,
    )
    return PlanResponse(source=repos.zones.source, synthetic=repos.zones.synthetic, plan=plan)
