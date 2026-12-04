"""Advisors record activities with the businesses of the zones assigned to them or their team.

Runs inside a transaction rolled back against the restored data.
"""

from datetime import date, timedelta

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from nawi.auth import Scope
from nawi.db import get_engine
from nawi.db.models import BusinessRegistry, Team, TeamMember, User, ZoneAssignment
from nawi.schemas import ActivityIn
from nawi.services import businesses, pilot
from nawi.services.users import to_out

pytestmark = pytest.mark.db


def test_an_activity_is_about_a_person_or_a_business():
    with pytest.raises(ValidationError):
        ActivityIn(channel="visita", result="contactado")
    with pytest.raises(ValidationError):
        ActivityIn(dni="12345678", ruc="20123456789", channel="visita", result="contactado")
    assert ActivityIn(ruc="20123456789", channel="visita", result="contactado").dni is None


@pytest.fixture
def zone():
    """A team of the pilot tienda with one zone today, a member and an advisor outside it."""
    with get_engine().connect() as connection:
        transaction = connection.begin()
        session = Session(connection)
        leader = session.scalar(select(User).where(User.username == "lider.institucional"))
        team = leader and session.scalar(select(Team).where(Team.branch == leader.branch))
        if team is None:
            session.close()
            transaction.rollback()
            pytest.skip("demo users not seeded")
        members = set(
            session.scalars(select(TeamMember.user_id).where(TeamMember.team_id == team.id))
        )
        outsider = session.scalar(
            select(User).where(
                User.role == "asesor", User.branch == leader.branch, User.id.not_in(members)
            )
        )
        h3 = session.scalar(
            select(BusinessRegistry.h3)
            .where(BusinessRegistry.h3.is_not(None), BusinessRegistry.district == "Trujillo")
            .limit(1)
        )
        other_h3 = session.scalar(
            select(BusinessRegistry.h3).where(
                BusinessRegistry.h3.is_not(None), BusinessRegistry.h3 != h3
            )
        )
        if h3 is None or outsider is None:
            session.close()
            transaction.rollback()
            pytest.skip("run `nawi businesses locate` first")
        session.execute(delete(ZoneAssignment).where(ZoneAssignment.branch == leader.branch))
        today = date.today()
        session.add(
            ZoneAssignment(
                h3=h3,
                branch=leader.branch,
                team_id=team.id,
                assigned_by=leader.id,
                starts_on=today - timedelta(days=1),
                ends_on=today + timedelta(days=7),
            )
        )
        session.flush()
        member = session.get(User, sorted(members)[0])
        yield session, h3, other_h3, member, outsider, leader
        session.close()
        transaction.rollback()


def _ruc(session, h3):
    return session.scalar(select(BusinessRegistry.ruc).where(BusinessRegistry.h3 == h3))


def test_a_team_member_records_with_a_business_of_the_zone(zone):
    session, h3, _, member, _, leader = zone
    scope = Scope(to_out(member))
    ruc = _ruc(session, h3)
    before = next(a for a in pilot.progress(session, scope, None).advisors)
    body = ActivityIn(ruc=ruc, channel="visita", result="desembolsado", amount=8000)
    out = pilot.record_activity(session, scope, body)
    assert (out.ruc, out.dni, out.origin) == (ruc, None, "zona") and out.person_name

    after = next(a for a in pilot.progress(session, scope, None).advisors)
    assert after.contacts == before.contacts + 1
    assert after.disbursements == before.disbursements + 1
    assert after.disbursed_amount == before.disbursed_amount + 8000

    # The whole team sees the mark; the leader too, without the button.
    card = businesses.zone_businesses(
        session, h3, can_record=pilot.can_record_in_zone(session, scope, h3)
    )
    row = next(b for b in card.businesses if b.ruc == ruc)
    assert card.can_record and row.last_activity.result == "desembolsado"
    assert row.last_activity.advisor_name == member.full_name and row.last_activity.count == 1
    assert not pilot.can_record_in_zone(session, Scope(to_out(leader)), h3)
    assert [a.id for a in pilot.business_activities(session, h3, ruc)] == [out.id]
    assert out.id in {a.id for a in pilot.recent_activities(session, scope, 10)}


def test_only_the_zones_of_the_advisor_or_their_team(zone):
    session, h3, other_h3, member, outsider, leader = zone
    body = ActivityIn(ruc=_ruc(session, h3), channel="llamada", result="interesado")
    with pytest.raises(HTTPException) as error:
        pilot.record_activity(session, Scope(to_out(outsider)), body)
    assert error.value.status_code == 403
    with pytest.raises(HTTPException) as error:
        pilot.record_activity(session, Scope(to_out(leader)), body)
    assert error.value.status_code == 403
    elsewhere = ActivityIn(ruc=_ruc(session, other_h3), channel="visita", result="contactado")
    with pytest.raises(HTTPException) as error:
        pilot.record_activity(session, Scope(to_out(member)), elsewhere)
    assert error.value.status_code == 403
    unplaced = session.scalar(select(BusinessRegistry.ruc).where(BusinessRegistry.h3.is_(None)))
    if unplaced:
        lost = ActivityIn(ruc=unplaced, channel="visita", result="contactado")
        with pytest.raises(HTTPException) as error:
            pilot.record_activity(session, Scope(to_out(member)), lost)
        assert error.value.status_code == 404
    with pytest.raises(HTTPException) as error:
        pilot.record_activity(
            session, Scope(to_out(member)), body.model_copy(update={"result": "desembolsado"})
        )
    assert error.value.status_code == 422
