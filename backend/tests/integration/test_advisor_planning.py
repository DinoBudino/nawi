"""Planning invariants use a transaction rolled back against the restored data."""

from datetime import date

import pytest
from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from nawi.auth import Scope
from nawi.db import get_engine
from nawi.db.models import Cell, TeamMember, User, ZoneAssignment
from nawi.schemas import AssignmentIn, TeamIn, TeamMembershipIn
from nawi.services import pilot
from nawi.services.users import to_out

pytestmark = pytest.mark.db


@pytest.fixture
def planning():
    with get_engine().connect() as connection:
        transaction = connection.begin()
        session = Session(connection)
        leader = session.scalar(select(User).where(User.role == "lider", User.branch.is_not(None)))
        advisor = leader and session.scalar(
            select(User).where(User.role == "asesor", User.branch == leader.branch)
        )
        if leader is None or advisor is None:  # CI migrates an empty database
            session.close()
            transaction.rollback()
            pytest.skip("demo users not seeded")
        session.execute(delete(ZoneAssignment).where(ZoneAssignment.branch == leader.branch))
        session.execute(delete(TeamMember).where(TeamMember.user_id == advisor.id))
        yield session, Scope(to_out(leader)), advisor.id
        session.close()
        transaction.rollback()


def team(name, uid, start, end):
    return TeamIn(
        name=name,
        memberships=[
            TeamMembershipIn(
                user_id=uid,
                starts_on=date(2027, 1, start),
                ends_on=date(2027, 1, end),
            )
        ],
    )


def test_membership_periods_and_inclusive_overlap(planning):
    session, scope, uid = planning
    first = pilot.save_team(session, scope, team("Primera semana", uid, 1, 7))
    second = pilot.save_team(session, scope, team("Segunda semana", uid, 8, 14))
    assert first.id != second.id
    with pytest.raises(HTTPException) as error:
        pilot.save_team(session, scope, team("Cruce", uid, 7, 9))
    assert error.value.status_code == 409
    assert "Primera semana" in error.value.detail


def test_zones_are_shared_and_an_advisor_works_several(planning):
    session, scope, uid = planning
    group = pilot.save_team(session, scope, team("Equipo de campo", uid, 1, 14))
    cells = session.scalars(select(Cell.h3).limit(3)).all()
    body = AssignmentIn(
        h3=cells[0], team_id=group.id, starts_on=date(2027, 1, 1), ends_on=date(2027, 1, 7)
    )
    assignment = pilot.create_assignment(session, scope, body)
    # The same advisor, alone, in other zones on the same days: allowed.
    direct = AssignmentIn(
        h3=cells[1], advisor_id=uid, starts_on=date(2027, 1, 7), ends_on=date(2027, 1, 8)
    )
    other = pilot.create_assignment(session, scope, direct)
    third = pilot.create_assignment(session, scope, direct.model_copy(update={"h3": cells[2]}))
    # Another advisor of the tienda, outside the team, in the team's zone on the same days.
    colleague = session.scalar(
        select(User.id).where(
            User.role == "asesor", User.branch == scope.user.branch, User.id != uid
        )
    )
    shared = pilot.create_assignment(
        session, scope, direct.model_copy(update={"h3": cells[0], "advisor_id": colleague})
    )
    mine = [a.h3 for a in pilot.list_assignments(session, scope).assignments]
    assert {cells[0], cells[1], cells[2]} <= set(mine) and mine.count(cells[0]) >= 2
    # The same advisor twice in the same zone and days is a duplicate, naming who has it.
    with pytest.raises(HTTPException) as error:
        pilot.create_assignment(session, scope, direct)
    assert error.value.status_code == 409 and "ya tiene" in error.value.detail
    # Later dates for the same advisor and zone: allowed.
    later = pilot.create_assignment(
        session,
        scope,
        direct.model_copy(update={"starts_on": date(2027, 2, 1), "ends_on": date(2027, 2, 5)}),
    )
    updated = pilot.create_assignment(
        session, scope, body.model_copy(update={"ends_on": date(2027, 1, 6)}), assignment.id
    )
    assert updated.ends_on == date(2027, 1, 6)
    for row in (other, third, shared, later):
        pilot.delete_assignment(session, scope, row.id)
    session.flush()
    left = {a.id for a in pilot.list_assignments(session, scope).assignments}
    assert not {other.id, third.id, shared.id, later.id} & left


def test_invalid_dates_and_foreign_advisor(planning):
    session, scope, uid = planning
    with pytest.raises(HTTPException) as error:
        pilot.save_team(session, scope, team("Fechas inválidas", uid, 10, 1))
    assert error.value.status_code == 422
    foreign = session.scalar(
        select(User.id).where(
            User.role == "asesor",
            User.branch != scope.user.branch,
        )
    )
    with pytest.raises(HTTPException) as error:
        pilot.save_team(session, scope, team("Otra tienda", foreign, 1, 7))
    assert error.value.status_code == 403
