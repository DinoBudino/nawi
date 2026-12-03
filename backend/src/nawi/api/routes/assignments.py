"""Zones handed by branch leaders to teams or advisors."""

from fastapi import APIRouter

from nawi.api.deps import DbDep, ScopeDep
from nawi.schemas import AssignmentIn, AssignmentOut, AssignmentsResponse
from nawi.services import pilot

router = APIRouter(tags=["assignments"])


@router.get("/assignments")
def assignments(db: DbDep, scope: ScopeDep) -> AssignmentsResponse:
    return pilot.list_assignments(db, scope)


@router.post("/assignments", status_code=201)
def assign(body: AssignmentIn, db: DbDep, scope: ScopeDep) -> AssignmentOut:
    return pilot.create_assignment(db, scope, body)


@router.delete("/assignments/{assignment_id}", status_code=204)
def unassign(assignment_id: int, db: DbDep, scope: ScopeDep) -> None:
    pilot.delete_assignment(db, scope, assignment_id)
