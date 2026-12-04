"""Zones handed by branch leaders to teams or advisors."""

from fastapi import APIRouter, HTTPException

from nawi.api.deps import DbDep, ReposDep, ScopeDep, require_role
from nawi.schemas import AssignmentIn, AssignmentOut, AssignmentsResponse, TeamIn, TeamOut
from nawi.services import pilot

router = APIRouter(tags=["assignments"])


@router.get("/assignments", dependencies=[require_role("lider", "asesor")])
def assignments(db: DbDep, scope: ScopeDep) -> AssignmentsResponse:
    return pilot.list_assignments(db, scope)


@router.post("/assignments", status_code=201, dependencies=[require_role("lider")])
def assign(body: AssignmentIn, db: DbDep, scope: ScopeDep, repos: ReposDep) -> AssignmentOut:
    if repos.zones.get(body.h3) is None:
        raise HTTPException(403, "Zona fuera del ámbito de tu tienda o sin estimación confiable")
    return pilot.create_assignment(db, scope, body)


@router.put("/assignments/{assignment_id}")
def edit_assignment(
    assignment_id: int, body: AssignmentIn, db: DbDep, scope: ScopeDep, repos: ReposDep
) -> AssignmentOut:
    if repos.zones.get(body.h3) is None:
        raise HTTPException(403, "Zona fuera del ámbito de tu tienda o sin estimación confiable")
    return pilot.create_assignment(db, scope, body, assignment_id)


@router.post("/teams", status_code=201)
def create_team(body: TeamIn, db: DbDep, scope: ScopeDep) -> TeamOut:
    return pilot.save_team(db, scope, body)


@router.put("/teams/{team_id}")
def edit_team(team_id: int, body: TeamIn, db: DbDep, scope: ScopeDep) -> TeamOut:
    return pilot.save_team(db, scope, body, team_id)


@router.delete("/assignments/{assignment_id}", status_code=204)
def unassign(assignment_id: int, db: DbDep, scope: ScopeDep) -> None:
    pilot.delete_assignment(db, scope, assignment_id)
