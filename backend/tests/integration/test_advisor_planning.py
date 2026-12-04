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


def test_assignment_dates_edit_removal_and_team_direct_conflict(planning):
    session, scope, uid = planning
    group = pilot.save_team(session, scope, team("Equipo de campo", uid, 1, 14))
    cells = session.scalars(select(Cell.h3).limit(2)).all()
    body = AssignmentIn(
        h3=cells[0], team_id=group.id, starts_on=date(2027, 1, 1), ends_on=date(2027, 1, 7)
    )
    assignment = pilot.create_assignment(session, scope, body)
    direct = AssignmentIn(
        h3=cells[1], advisor_id=uid, starts_on=date(2027, 1, 7), ends_on=date(2027, 1, 8)
    )
    with pytest.raises(HTTPException) as error:
        pilot.create_assignment(session, scope, direct)
    assert error.value.status_code == 409
    updated = pilot.create_assignment(
        session, scope, body.model_copy(update={"ends_on": date(2027, 1, 6)}), assignment.id
    )
    assert updated.ends_on == date(2027, 1, 6)
    other = pilot.create_assignment(session, scope, direct)
    pilot.delete_assignment(session, scope, other.id)
    session.flush()
    assert other.id not in {a.id for a in pilot.list_assignments(session, scope).assignments}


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
