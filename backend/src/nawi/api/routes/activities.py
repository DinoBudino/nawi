"""Activities (gestiones) recorded by advisors, and progress against monthly goals."""

from typing import Annotated

from fastapi import APIRouter, Query

from nawi.api.deps import DbDep, ScopeDep
from nawi.schemas import ActivityIn, ActivityOut, ProgressResponse
from nawi.services import pilot

router = APIRouter(tags=["activities"])


@router.post("/activities", status_code=201)
def record(body: ActivityIn, db: DbDep, scope: ScopeDep) -> ActivityOut:
    return pilot.record_activity(db, scope, body)


@router.get("/activities")
def recent(
    db: DbDep, scope: ScopeDep, limit: Annotated[int, Query(ge=1, le=200)] = 50
) -> list[ActivityOut]:
    return pilot.recent_activities(db, scope, limit)


@router.get("/progress")
def progress(
    db: DbDep,
    scope: ScopeDep,
    period: Annotated[str | None, Query(pattern=r"^\d{4}-\d{2}$")] = None,
) -> ProgressResponse:
    """Advisor: own progress. Leader: per advisor and team. Zonal head: per branch."""
    return pilot.progress(db, scope, period)
