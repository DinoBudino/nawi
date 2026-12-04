"""Write the synthetic pilot data: `nawi seed users` then `nawi seed portfolio`."""

from datetime import date

import pandas as pd
from sqlalchemy import Engine, delete, insert, select, text
from sqlalchemy.orm import Session

from nawi.auth import hash_password
from nawi.db.models import (
    ClientActivity,
    Goal,
    PortfolioClient,
    RccDebt,
    RccDebtor,
    Team,
    TeamMember,
    User,
    ZoneAssignment,
)
from nawi.geo.branches import PILOT_BRANCH, SEDE_2
from nawi.synthetic.people import demo_people, sede_branches
from nawi.synthetic.portfolio import ASSIGN_MINUTES, Advisor, SyntheticData, generate

DEFAULT_TICKET = 13_465  # Caja Trujillo, SBS October 2026, when no model run is stored


def seed_users(engine: Engine, password: str, seed: int = 42) -> int:
    """Create (or recreate) the demo users and teams of Sede 2. Returns how many users."""
    if len(password) < 8:
        raise ValueError("DEMO_PASSWORD must have at least 8 characters")
    people = demo_people(seed)
    hashed = hash_password(password)  # one hash: same password for every demo user
    with Session(engine) as session, session.begin():
        _clear_people(session)
        ids: dict[str, int] = {}
        for p in people:  # bosses come first in demo_people
            user = User(
                username=p.username,
                full_name=p.full_name,
                role=p.role,
                branch=p.branch,
                sede=p.sede,
                supervisor_id=ids.get(p.supervisor) if p.supervisor else None,
                password_hash=hashed,
            )
            session.add(user)
            session.flush()
            ids[p.username] = user.id
        teams: dict[tuple[str, str], int] = {}
        for p in people:
            if p.team is None or p.branch is None:
                continue
            key = (p.branch, p.team)
            if key not in teams:
                leader = next(x for x in people if x.role == "lider" and x.branch == p.branch)
                team = Team(name=p.team, branch=p.branch, leader_id=ids[leader.username])
                session.add(team)
                session.flush()
                teams[key] = team.id
            session.add(TeamMember(team_id=teams[key], user_id=ids[p.username]))
    return len(people)


def _clear_people(session: Session) -> None:
    for model in (ClientActivity, Goal, ZoneAssignment, TeamMember, Team):
        session.execute(delete(model))
    session.execute(text("UPDATE app.portfolio_clients SET advisor_id = NULL"))
    session.execute(text("UPDATE app.users SET supervisor_id = NULL"))
    session.execute(delete(User))


def _advisors(session: Session) -> list[Advisor]:
    rows = session.execute(
        select(User.id, User.username, User.branch, User.supervisor_id, TeamMember.team_id)
        .outerjoin(TeamMember, TeamMember.user_id == User.id)
        .where(User.role == "asesor", User.branch.in_(sede_branches(SEDE_2)))
        .order_by(User.id)
    )
    return [Advisor(r.id, r.username, r.branch, r.supervisor_id, r.team_id) for r in rows]


def load_cells(engine: Engine) -> pd.DataFrame:
    """Scored zones with what the generator needs (centroid, population, served, branch)."""
    query = text(
        """
        WITH latest AS (SELECT max(id) AS id FROM analytics.model_runs)
        SELECT c.h3, ST_Y(c.centroid) AS lat, ST_X(c.centroid) AS lng,
               f.population::float AS population,
               coalesce(p.served, 0) AS served, coalesce(p.gap, 0)::float AS gap,
               coalesce(p.is_profitable, false) AS is_profitable,
               CASE WHEN coalesce(p.potential_p50, 0) > 0
                    THEN greatest(0, least(1, 1 - (p.potential_p90 - p.potential_p10)
                                                   / p.potential_p50))::float
                    ELSE 0 END AS certainty,
               f.extra->>'nearest_branch' AS nearest_branch,
               (f.extra->'minutes_by_branch'->>:pilot)::float AS pilot_minutes,
               f.extra->'minutes_by_branch' AS minutes_by_branch
        FROM core.cells c
        JOIN analytics.cell_features f USING (h3)
        LEFT JOIN analytics.predictions p ON p.h3 = c.h3 AND p.run_id = (SELECT id FROM latest)
        """
    )
    with engine.connect() as conn:
        cells = pd.read_sql(query, conn, params={"pilot": PILOT_BRANCH})
    cells["population"] = cells["population"].fillna(0)
    cells["pilot_minutes"] = cells["pilot_minutes"].fillna(999)
    branches = sede_branches(SEDE_2)
    cells["sede2"] = cells["minutes_by_branch"].map(
        lambda m: any((m or {}).get(b, 999) <= ASSIGN_MINUTES for b in branches)
    )
    return cells


def _ticket(engine: Engine) -> float:
    with engine.connect() as conn:
        value = conn.scalar(
            text(
                "SELECT (params->'unit_economics'->>'ticket')::float "
                "FROM analytics.model_runs ORDER BY id DESC LIMIT 1"
            )
        )
    return float(value or DEFAULT_TICKET)


def seed_portfolio(engine: Engine, as_of: date, seed: int = 42) -> SyntheticData:
    """Replace the synthetic portfolio, RCC, assignments, goals and activity history."""
    cells = load_cells(engine)
    with Session(engine) as session, session.begin():
        advisors = _advisors(session)
        businesses = pd.read_sql(
            text("SELECT ruc, h3 FROM core.business_registry WHERE h3 IS NOT NULL"),
            session.connection(),
        )
        data = generate(cells, advisors, _ticket(engine), as_of, seed, businesses)
        for model in (ClientActivity, Goal, ZoneAssignment, RccDebt, RccDebtor, PortfolioClient):
            session.execute(delete(model))
        for model, rows in (
            (PortfolioClient, data.clients),
            (RccDebtor, data.debtors),
            (RccDebt, data.debts),
            (ZoneAssignment, data.assignments),
            (Goal, data.goals),
            (ClientActivity, data.activities),
        ):
            if rows:
                session.execute(insert(model), rows)
    return data
