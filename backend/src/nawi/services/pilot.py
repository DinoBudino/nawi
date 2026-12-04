"""The pilot's field work: portfolio, RCC prospects, activities, zone assignments and progress.

Every function takes the caller's `Scope` and only returns what that role may see:
an advisor sees their own clients and zones, a leader their branch, the zonal head their sede.
All people here are synthetic (see `nawi.synthetic`).
"""

from collections import defaultdict
from datetime import UTC, date, datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import Float, and_, delete, func, or_, select
from sqlalchemy.dialects.postgresql import array
from sqlalchemy.orm import Session, aliased

from nawi.auth import Scope
from nawi.db.models import (
    BusinessRegistry,
    Cell,
    CellFeatures,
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
from nawi.schemas import (
    ActivityIn,
    ActivityOut,
    AssignmentIn,
    AssignmentOut,
    AssignmentsResponse,
    ClientDetailResponse,
    DailyPoint,
    PortfolioFilters,
    PortfolioResponse,
    PortfolioRow,
    PortfolioSummary,
    Progress,
    ProgressResponse,
    ProspectDetailResponse,
    ProspectOut,
    ProspectsResponse,
    RccDebtOut,
    TeamIn,
    TeamMembershipIn,
    TeamOut,
    ZoneCount,
)
from nawi.services.users import to_out

LIMA = timezone(timedelta(hours=-5))
RATING_ORDER = {"Normal": 0, "CPP": 1, "Deficiente": 2, "Dudoso": 3, "Pérdida": 4}
PROSPECT_RATINGS = ("Normal", "CPP")  # people worth offering a loan to
ROLLING_DAYS = 30
BRANCH_REACH_MINUTES = 15  # initial tienda map scope
EFFECTIVE = ("contactado", "interesado", "solicitud", "desembolsado", "rechazado")


# ── helpers ────────────────────────────────────────────────────────────────


def _assigned_zones(session: Session, advisor_id: int) -> set[str]:
    """Zones handed to the advisor directly or to one of their teams."""
    today = datetime.now(LIMA).date()
    teams = select(TeamMember.team_id).where(
        TeamMember.user_id == advisor_id, TeamMember.starts_on <= today, TeamMember.ends_on >= today
    )
    rows = session.scalars(
        select(ZoneAssignment.h3).where(
            ZoneAssignment.active,
            ZoneAssignment.starts_on <= today,
            ZoneAssignment.ends_on >= today,
            or_(ZoneAssignment.advisor_id == advisor_id, ZoneAssignment.team_id.in_(teams)),
        )
    )
    return set(rows)


def _zones_in_scope(session: Session, scope: Scope) -> set[str] | None:
    """Zones whose people the user may see. An advisor: the zones assigned to them or their
    team (or, before any assignment, those near their branch). A leader or zonal head: zones
    within BRANCH_REACH_MINUTES of their branches, plus the zones their branches assigned."""
    if scope.role == "asesor":
        zones = _assigned_zones(session, scope.user.id)
        if zones:
            return zones
    branches = sorted(scope.branches())
    if not branches:
        return set()
    minutes = CellFeatures.extra["minutes_by_branch"]
    near = or_(*(minutes[b].astext.cast(Float) <= BRANCH_REACH_MINUTES for b in branches))
    zones = set(session.scalars(select(CellFeatures.h3).where(near)))
    assigned = select(ZoneAssignment.h3).where(
        ZoneAssignment.active,
        ZoneAssignment.branch.in_(branches),
        ZoneAssignment.starts_on <= datetime.now(LIMA).date(),
        ZoneAssignment.ends_on >= datetime.now(LIMA).date(),
    )
    return zones | set(session.scalars(assigned))


def _advisor_names(session: Session) -> dict[int, str]:
    return dict(session.execute(select(User.id, User.full_name)).all())


def _zone_names(session: Session) -> dict[str, str]:
    return dict(session.execute(select(Cell.h3, Cell.name)).all())


def _client_row(c: PortfolioClient, advisors: dict[int, str]) -> PortfolioRow:
    data = {k: getattr(c, k) for k in PortfolioRow.model_fields if hasattr(c, k)}
    return PortfolioRow(**data, advisor_name=advisors.get(c.advisor_id or -1))


def _debts(session: Session, dni: str) -> list[RccDebtOut]:
    rows = session.scalars(select(RccDebt).where(RccDebt.dni == dni).order_by(RccDebt.entity))
    return [
        RccDebtOut(
            entity=d.entity,
            credit_type=d.credit_type,
            balance=float(d.balance),
            rating=d.rating,
            days_past_due=d.days_past_due,
            period=d.period,
        )
        for d in rows
    ]


def _rcc_for(session: Session, scope: Scope, dni: str) -> list[RccDebtOut]:
    """The person's RCC debts; only the zonal head may see them."""
    return _debts(session, dni) if scope.role == "jefe_zonal" else []


def _activity_out(
    a: ClientActivity,
    advisors: dict[int, str],
    names: dict[str, str],
    clients: set[str] | frozenset[str] = frozenset(),
):
    """`names` maps a DNI or a RUC to the person's or the business's name."""
    origin = "zona" if a.ruc else ("cartera" if a.dni in clients else "prospecto")
    return ActivityOut(
        id=a.id,
        dni=a.dni,
        ruc=a.ruc,
        origin=origin,
        person_name=names.get(a.ruc or a.dni or ""),
        advisor_id=a.advisor_id,
        advisor_name=advisors.get(a.advisor_id),
        at=a.at,
        channel=a.channel,
        result=a.result,  # type: ignore[arg-type]
        amount=float(a.amount) if a.amount is not None else None,
        notes=a.notes,
        is_synthetic=a.is_synthetic,
    )


def _activities(session: Session, dni: str) -> list[ActivityOut]:
    rows = session.scalars(
        select(ClientActivity).where(ClientActivity.dni == dni).order_by(ClientActivity.at.desc())
    ).all()
    names = {dni: session.scalar(select(RccDebtor.full_name).where(RccDebtor.dni == dni)) or ""}
    advisors = _advisor_names(session)
    return [_activity_out(a, advisors, names, _clients(session, {dni})) for a in rows]


def _clients(session: Session, dnis: set[str]) -> set[str]:
    """Which of these DNIs belong to the synthetic portfolio (the rest are RCC prospects)."""
    if not dnis:
        return set()
    return set(session.scalars(select(PortfolioClient.dni).where(PortfolioClient.dni.in_(dnis))))


def _names(session: Session, rows: list[ClientActivity]) -> dict[str, str]:
    """Names of the people (by DNI) and businesses (by RUC) of these activities."""
    dnis = {a.dni for a in rows if a.dni}
    rucs = {a.ruc for a in rows if a.ruc}
    names: dict[str, str] = {}
    if dnis:
        names |= dict(
            session.execute(
                select(RccDebtor.dni, RccDebtor.full_name).where(RccDebtor.dni.in_(dnis))
            ).all()
        )
    if rucs:
        names |= dict(
            session.execute(
                select(BusinessRegistry.ruc, BusinessRegistry.name).where(
                    BusinessRegistry.ruc.in_(rucs)
                )
            ).all()
        )
    return names


def _client_in_scope(c: PortfolioClient, scope: Scope) -> bool:
    if scope.role == "asesor":
        return c.advisor_id == scope.user.id
    return scope.can_see_branch(c.branch)


# ── portfolio ──────────────────────────────────────────────────────────────


def list_portfolio(session: Session, scope: Scope, f: PortfolioFilters) -> PortfolioResponse:
    stmt = select(PortfolioClient)
    if scope.role == "asesor":
        stmt = stmt.where(PortfolioClient.advisor_id == scope.user.id)
    else:
        stmt = stmt.where(PortfolioClient.branch.in_(scope.branches()))
    conditions = []
    if f.status:
        conditions.append(PortfolioClient.accounting_status.in_(f.status))
    if f.dpd_min is not None:
        conditions.append(PortfolioClient.days_past_due >= f.dpd_min)
    if f.dpd_max is not None:
        conditions.append(PortfolioClient.days_past_due <= f.dpd_max)
    if f.paid_min is not None:
        conditions.append(PortfolioClient.installments_paid >= f.paid_min)
    if f.paid_max is not None:
        conditions.append(PortfolioClient.installments_paid <= f.paid_max)
    if f.disbursed_from:
        conditions.append(PortfolioClient.disbursed_on >= f.disbursed_from)
    if f.disbursed_to:
        conditions.append(PortfolioClient.disbursed_on <= f.disbursed_to)
    if f.cancelled_from:
        conditions.append(PortfolioClient.cancelled_on >= f.cancelled_from)
    if f.cancelled_to:
        conditions.append(PortfolioClient.cancelled_on <= f.cancelled_to)
    if f.advisor_id is not None and scope.role != "asesor":
        conditions.append(PortfolioClient.advisor_id == f.advisor_id)
    if f.product:
        conditions.append(PortfolioClient.product.in_(f.product))
    if f.q and f.q.strip():
        like = f"%{f.q.strip()}%"
        conditions.append(
            or_(
                PortfolioClient.full_name.ilike(like),
                PortfolioClient.dni.like(like),
                PortfolioClient.operation.like(like),
            )
        )
    if conditions:
        stmt = stmt.where(and_(*conditions))
    clients = session.scalars(stmt.order_by(PortfolioClient.full_name)).all()
    advisors = _advisor_names(session)
    rows = [_client_row(c, advisors) for c in clients]
    balance = sum(r.balance for r in rows)
    by_status: dict[str, int] = defaultdict(int)
    for r in rows:
        by_status[r.accounting_status] += 1
    overdue = sum(r.balance_overdue + r.balance_judicial for r in rows)
    return PortfolioResponse(
        summary=PortfolioSummary(
            clients=len(rows),
            balance=round(balance, 2),
            by_status=dict(by_status),
            overdue_ratio=round(overdue / balance, 4) if balance else 0.0,
        ),
        clients=rows,
    )


def client_detail(session: Session, scope: Scope, operation: str) -> ClientDetailResponse:
    client = session.scalar(select(PortfolioClient).where(PortfolioClient.operation == operation))
    if client is None or not _client_in_scope(client, scope):
        raise HTTPException(404, "Cliente no encontrado en tu cartera")
    return ClientDetailResponse(
        client=_client_row(client, _advisor_names(session)),
        zone_name=_zone_names(session).get(client.h3 or ""),
        rcc=_rcc_for(session, scope, client.dni),
        activities=_activities(session, client.dni),
    )


# ── RCC prospects ──────────────────────────────────────────────────────────


def _prospect_query(zones: set[str]):
    clients = select(PortfolioClient.dni)
    worst = func.max(func.array_position(array(list(RATING_ORDER)), RccDebt.rating))
    return (
        select(
            RccDebtor,
            func.count(RccDebt.id).label("lenders"),
            func.coalesce(func.sum(RccDebt.balance), 0).label("total_debt"),
            worst.label("worst"),
        )
        .join(RccDebt, RccDebt.dni == RccDebtor.dni)
        .where(RccDebtor.h3.in_(zones), RccDebtor.dni.not_in(clients))
        .group_by(RccDebtor.dni)
        .having(worst <= len(PROSPECT_RATINGS))
    )


def _last_results(session: Session, dnis: list[str]) -> dict[str, str]:
    if not dnis:
        return {}
    ranked = (
        select(
            ClientActivity.dni,
            ClientActivity.result,
            func.row_number()
            .over(partition_by=ClientActivity.dni, order_by=ClientActivity.at.desc())
            .label("n"),
        )
        .where(ClientActivity.dni.in_(dnis))
        .subquery()
    )
    return dict(session.execute(select(ranked.c.dni, ranked.c.result).where(ranked.c.n == 1)).all())


def _prospect_out(row, names: dict[str, str], last: dict[str, str]) -> ProspectOut:
    d: RccDebtor = row[0]
    return ProspectOut(
        dni=d.dni,
        full_name=d.full_name,
        phone=d.phone,
        h3=d.h3,
        zone_name=names.get(d.h3 or ""),
        lat=d.lat,
        lng=d.lng,
        lenders=row.lenders,
        total_debt=float(row.total_debt),
        worst_rating=list(RATING_ORDER)[int(row.worst) - 1],
        last_result=last.get(d.dni),
    )


def list_prospects(
    session: Session, scope: Scope, h3: str | None, limit: int, offset: int
) -> ProspectsResponse:
    zones = _zones_in_scope(session, scope) or set()
    if h3:
        zones = zones & {h3}
    base = _prospect_query(zones).subquery()
    total = session.scalar(select(func.count()).select_from(base)) or 0
    by_zone = dict(
        session.execute(
            select(base.c.h3, func.count()).group_by(base.c.h3).order_by(base.c.h3)
        ).all()
    )
    rows = session.execute(
        _prospect_query(zones)
        .order_by(func.sum(RccDebt.balance).desc(), RccDebtor.dni)
        .limit(limit)
        .offset(offset)
    ).all()
    names = _zone_names(session)
    last = _last_results(session, [r[0].dni for r in rows])
    return ProspectsResponse(
        total=total,
        prospects=[_prospect_out(r, names, last) for r in rows],
        by_zone=sorted(
            (ZoneCount(h3=k, zone_name=names.get(k), count=v) for k, v in by_zone.items() if k),
            key=lambda z: -z.count,
        ),
    )


def prospect_detail(session: Session, scope: Scope, dni: str) -> ProspectDetailResponse:
    zones = _zones_in_scope(session, scope) or set()
    row = session.execute(_prospect_query(zones).where(RccDebtor.dni == dni)).first()
    if row is None:
        raise HTTPException(404, "Persona no encontrada en tus zonas")
    names = _zone_names(session)
    return ProspectDetailResponse(
        prospect=_prospect_out(row, names, _last_results(session, [dni])),
        rcc=_rcc_for(session, scope, dni),
        activities=_activities(session, dni),
    )


# ── activities ─────────────────────────────────────────────────────────────


def record_activity(session: Session, scope: Scope, body: ActivityIn) -> ActivityOut:
    if scope.role != "asesor":
        raise HTTPException(403, "Solo los asesores registran gestiones")
    if body.result == "desembolsado" and body.amount is None:
        raise HTTPException(422, "Indica el monto desembolsado")
    if body.ruc is not None:
        return _record_business_activity(session, scope, body)
    person = session.get(RccDebtor, body.dni)
    if person is None:
        raise HTTPException(404, "DNI no encontrado")
    client = session.scalar(select(PortfolioClient).where(PortfolioClient.dni == body.dni))
    if client is not None:
        if client.advisor_id != scope.user.id:
            raise HTTPException(403, "Ese cliente es de otro asesor")
    elif person.h3 not in (_zones_in_scope(session, scope) or set()):
        raise HTTPException(403, "Esa persona no está en tus zonas")
    activity = ClientActivity(
        dni=body.dni,
        advisor_id=scope.user.id,
        at=datetime.now(UTC),
        channel=body.channel,
        result=body.result,
        amount=body.amount if body.result == "desembolsado" else None,
        notes=body.notes,
        h3=person.h3,
        is_synthetic=False,
    )
    session.add(activity)
    session.flush()
    return _activity_out(
        activity,
        _advisor_names(session),
        {person.dni: person.full_name},
        {person.dni} if client is not None else set(),
    )


def _record_business_activity(session: Session, scope: Scope, body: ActivityIn) -> ActivityOut:
    """A business of a zone assigned today to the advisor or to their team."""
    business = session.get(BusinessRegistry, body.ruc)
    if business is None or business.h3 is None:
        raise HTTPException(404, "Negocio no encontrado en el mapa")
    if business.h3 not in _assigned_zones(session, scope.user.id):
        raise HTTPException(403, "Ese negocio no está en una zona asignada a ti o a tu equipo")
    activity = ClientActivity(
        ruc=business.ruc,
        advisor_id=scope.user.id,
        at=datetime.now(UTC),
        channel=body.channel,
        result=body.result,
        amount=body.amount if body.result == "desembolsado" else None,
        notes=body.notes,
        h3=business.h3,
        is_synthetic=False,
    )
    session.add(activity)
    session.flush()
    return _activity_out(activity, _advisor_names(session), {business.ruc: business.name})


def business_activities(session: Session, h3: str, ruc: str) -> list[ActivityOut]:
    """Every activity recorded with a business of the zone, newest first."""
    business = session.get(BusinessRegistry, ruc)
    if business is None or business.h3 != h3:
        raise HTTPException(404, "Negocio no encontrado en esta zona")
    rows = session.scalars(
        select(ClientActivity).where(ClientActivity.ruc == ruc).order_by(ClientActivity.at.desc())
    ).all()
    return [_activity_out(a, _advisor_names(session), {ruc: business.name}) for a in rows]


def can_record_in_zone(session: Session, scope: Scope, h3: str) -> bool:
    return scope.role == "asesor" and h3 in _assigned_zones(session, scope.user.id)


def recent_activities(session: Session, scope: Scope, limit: int) -> list[ActivityOut]:
    stmt = select(ClientActivity).join(User, User.id == ClientActivity.advisor_id)
    if scope.role == "asesor":
        stmt = stmt.where(ClientActivity.advisor_id == scope.user.id)
    else:
        stmt = stmt.where(User.branch.in_(scope.branches()))
    rows = session.scalars(stmt.order_by(ClientActivity.at.desc()).limit(limit)).all()
    names = _names(session, list(rows))
    clients = _clients(session, {a.dni for a in rows if a.dni})
    advisors = _advisor_names(session)
    return [_activity_out(a, advisors, names, clients) for a in rows]


# ── teams and zone assignments ─────────────────────────────────────────────


def _teams(session: Session, branches: set[str]) -> list[TeamOut]:
    teams = session.scalars(select(Team).where(Team.branch.in_(branches)).order_by(Team.id)).all()
    out = []
    for t in teams:
        members = session.scalars(
            select(User)
            .join(TeamMember, TeamMember.user_id == User.id)
            .where(TeamMember.team_id == t.id)
            .order_by(User.full_name)
        ).all()
        out.append(
            TeamOut(
                id=t.id,
                name=t.name,
                branch=t.branch,
                members=[to_out(u) for u in {u.id: u for u in members}.values()],
                memberships=[
                    TeamMembershipIn(user_id=m.user_id, starts_on=m.starts_on, ends_on=m.ends_on)
                    for m in session.scalars(select(TeamMember).where(TeamMember.team_id == t.id))
                ],
            )
        )
    return out


def list_assignments(session: Session, scope: Scope) -> AssignmentsResponse:
    stmt = select(ZoneAssignment).where(ZoneAssignment.active)
    if scope.role == "asesor":
        today = datetime.now(LIMA).date()
        teams = select(TeamMember.team_id).where(
            TeamMember.user_id == scope.user.id,
            TeamMember.starts_on <= today,
            TeamMember.ends_on >= today,
        )
        stmt = stmt.where(ZoneAssignment.starts_on <= today, ZoneAssignment.ends_on >= today)
        stmt = stmt.where(
            or_(ZoneAssignment.advisor_id == scope.user.id, ZoneAssignment.team_id.in_(teams))
        )
    else:
        stmt = stmt.where(ZoneAssignment.branch.in_(scope.branches()))
    rows = session.scalars(stmt.order_by(ZoneAssignment.branch, ZoneAssignment.id)).all()
    names = _zone_names(session)
    advisors = _advisor_names(session)
    team_names = dict(session.execute(select(Team.id, Team.name)).all())
    zones = {a.h3 for a in rows}
    counts: dict[str, int] = {}
    if zones:
        base = _prospect_query(zones).subquery()
        counts = dict(session.execute(select(base.c.h3, func.count()).group_by(base.c.h3)).all())
    return AssignmentsResponse(
        assignments=[
            AssignmentOut(
                id=a.id,
                h3=a.h3,
                zone_name=names.get(a.h3),
                branch=a.branch,
                team_id=a.team_id,
                team_name=team_names.get(a.team_id or -1),
                advisor_id=a.advisor_id,
                advisor_name=advisors.get(a.advisor_id or -1),
                assigned_at=a.assigned_at,
                prospects=counts.get(a.h3, 0),
                starts_on=a.starts_on,
                ends_on=a.ends_on,
            )
            for a in rows
        ],
        teams=_teams(session, scope.branches()),
        advisors=[
            to_out(u)
            for u in session.scalars(
                select(User)
                .where(User.role == "asesor", User.active, User.branch.in_(scope.branches()))
                .order_by(User.full_name)
            )
        ],
    )


def create_assignment(
    session: Session, scope: Scope, body: AssignmentIn, assignment_id: int | None = None
) -> AssignmentOut:
    if scope.role != "lider":
        raise HTTPException(403, "Solo el líder administrador asigna zonas")
    if (body.team_id is None) == (body.advisor_id is None):
        raise HTTPException(422, "Elige un equipo o un asesor (solo uno)")
    if session.get(Cell, body.h3) is None:
        raise HTTPException(404, "Zona no encontrada")
    branch = scope.user.branch or ""
    # Serialize schedule changes within the tienda, including concurrent requests.
    session.scalars(
        select(User).where(User.branch == branch).order_by(User.id).with_for_update()
    ).all()
    if body.starts_on > body.ends_on:
        raise HTTPException(422, "Desde debe ser anterior o igual a Hasta")
    if body.team_id is not None:
        team = session.get(Team, body.team_id)
        if team is None or team.branch != branch:
            raise HTTPException(403, "Ese equipo no es de tu tienda")
    if body.advisor_id is not None:
        advisor = session.get(User, body.advisor_id)
        if advisor is None or advisor.role != "asesor" or advisor.branch != branch:
            raise HTTPException(403, "Ese asesor no es de tu tienda")
    conflict = session.scalar(
        select(ZoneAssignment).where(
            ZoneAssignment.active,
            ZoneAssignment.branch == branch,
            ZoneAssignment.id != (assignment_id or -1),
            ZoneAssignment.starts_on <= body.ends_on,
            ZoneAssignment.ends_on >= body.starts_on,
            or_(
                ZoneAssignment.h3 == body.h3,
                ZoneAssignment.advisor_id == body.advisor_id if body.advisor_id else False,
                ZoneAssignment.team_id == body.team_id if body.team_id else False,
            ),
        )
    )
    if conflict:
        raise HTTPException(409, _conflict_detail(session, conflict, body.h3))
    if body.team_id:
        members = session.scalars(
            select(TeamMember).where(
                TeamMember.team_id == body.team_id,
                TeamMember.starts_on <= body.starts_on,
                TeamMember.ends_on >= body.ends_on,
            )
        ).all()
        if not members:
            raise HTTPException(
                422, "El equipo no tiene asesores disponibles durante todo el período"
            )
    candidate = ZoneAssignment(
        h3=body.h3,
        branch=branch,
        team_id=body.team_id,
        advisor_id=body.advisor_id,
        starts_on=body.starts_on,
        ends_on=body.ends_on,
    )
    _check_assignment_people(session, candidate, assignment_id)
    row = session.get(ZoneAssignment, assignment_id) if assignment_id else None
    if assignment_id and (row is None or not row.active or row.branch != branch):
        raise HTTPException(403, "No puedes editar esa asignación")
    if row is None:
        row = ZoneAssignment(branch=branch, assigned_by=scope.user.id)
        session.add(row)
    for key, value in body.model_dump().items():
        setattr(row, key, value)
    session.flush()
    out = next(a for a in list_assignments(session, scope).assignments if a.id == row.id)
    return out


def _period(start: date, end: date) -> str:
    """'del 01/12/2026 al 14/12/2026'; the database's open bounds read as no date."""
    since = "" if start <= date(1970, 1, 1) else f"del {start:%d/%m/%Y} "
    until = "sin fecha de fin" if end >= date(9999, 1, 1) else f"al {end:%d/%m/%Y}"
    return (since + until).strip()


def _conflict_detail(session: Session, other: ZoneAssignment, h3: str) -> str:
    zone = _zone_names(session).get(other.h3) or other.h3
    who = (
        session.get(Team, other.team_id).name
        if other.team_id
        else session.get(User, other.advisor_id).full_name
    )
    period = _period(other.starts_on, other.ends_on)
    if other.h3 == h3:
        return (
            f"{zone} ya está asignada a {who} {period}. Para sumar a alguien, agrégalo a ese "
            "equipo o elige otras fechas."
        )
    return f"{who} ya trabaja {zone} {period}. Elige otras fechas o quita esa asignación primero."


def _assignment_people(session: Session, row: ZoneAssignment):
    if row.advisor_id:
        return [(row.advisor_id, row.starts_on, row.ends_on)]
    return [
        (m.user_id, max(row.starts_on, m.starts_on), min(row.ends_on, m.ends_on))
        for m in session.scalars(
            select(TeamMember).where(
                TeamMember.team_id == row.team_id,
                TeamMember.starts_on <= row.ends_on,
                TeamMember.ends_on >= row.starts_on,
            )
        )
    ]


def _check_assignment_people(session: Session, row: ZoneAssignment, exclude: int | None):
    people = _assignment_people(session, row)
    for other in session.scalars(
        select(ZoneAssignment).where(
            ZoneAssignment.active,
            ZoneAssignment.branch == row.branch,
            ZoneAssignment.id != (exclude or -1),
            ZoneAssignment.starts_on <= row.ends_on,
            ZoneAssignment.ends_on >= row.starts_on,
        )
    ):
        for uid, start, end in people:
            for oid, other_start, other_end in _assignment_people(session, other):
                if uid == oid and start <= other_end and end >= other_start:
                    name = session.get(User, uid).full_name
                    zone = _zone_names(session).get(other.h3) or other.h3
                    raise HTTPException(
                        409,
                        f"{name} ya trabaja {zone} {_period(other.starts_on, other.ends_on)}. "
                        "Elige otras fechas o quita esa asignación primero.",
                    )


def save_team(session: Session, scope: Scope, body: TeamIn, team_id: int | None = None) -> TeamOut:
    if scope.role != "lider":
        raise HTTPException(403, "Solo el líder administra equipos")
    branch = scope.user.branch
    session.scalars(
        select(User).where(User.branch == branch).order_by(User.id).with_for_update()
    ).all()
    team = session.get(Team, team_id) if team_id else None
    if team_id and (team is None or team.branch != branch):
        raise HTTPException(403, "Ese equipo no es de tu tienda")
    for i, member in enumerate(body.memberships):
        user = session.get(User, member.user_id)
        if not user or not user.active or user.role != "asesor" or user.branch != branch:
            raise HTTPException(403, "El asesor no pertenece a tu tienda")
        if member.starts_on > member.ends_on:
            raise HTTPException(422, "Desde debe ser anterior o igual a Hasta")
        for other in body.memberships[:i]:
            if (
                other.user_id == member.user_id
                and other.starts_on <= member.ends_on
                and other.ends_on >= member.starts_on
            ):
                raise HTTPException(409, f"{user.full_name}: períodos superpuestos en este equipo")
        conflict = session.scalar(
            select(TeamMember).where(
                TeamMember.user_id == member.user_id,
                TeamMember.team_id != (team_id or -1),
                TeamMember.starts_on <= member.ends_on,
                TeamMember.ends_on >= member.starts_on,
            )
        )
        if conflict:
            name = session.get(Team, conflict.team_id).name
            raise HTTPException(
                409,
                f"{user.full_name} ya está en {name}: {conflict.starts_on} — {conflict.ends_on}",
            )
    if team is None:
        team = Team(name=body.name.strip(), branch=branch, leader_id=scope.user.id)
        session.add(team)
        session.flush()
    team.name = body.name.strip()
    session.execute(delete(TeamMember).where(TeamMember.team_id == team.id))
    for member in body.memberships:
        session.add(TeamMember(team_id=team.id, **member.model_dump()))
    session.flush()
    for assignment in session.scalars(
        select(ZoneAssignment).where(
            ZoneAssignment.active,
            ZoneAssignment.team_id == team.id,
        )
    ):
        _check_assignment_people(session, assignment, assignment.id)
    return next(t for t in _teams(session, scope.branches()) if t.id == team.id)


def delete_assignment(session: Session, scope: Scope, assignment_id: int) -> None:
    row = session.get(ZoneAssignment, assignment_id)
    if row is None or not row.active:
        raise HTTPException(404, "Asignación no encontrada")
    if scope.role != "lider" or row.branch != scope.user.branch:
        raise HTTPException(403, "Solo el líder de esa tienda puede quitarla")
    row.active = False


# ── progress ───────────────────────────────────────────────────────────────


def _period_bounds(period: str) -> tuple[datetime, datetime]:
    year, month = (int(x) for x in period.split("-"))
    start = datetime(year, month, 1, tzinfo=LIMA)
    end = datetime(year + (month == 12), month % 12 + 1, 1, tzinfo=LIMA)
    return start, end


def _ratio(value: float, target: float) -> float:
    return min(value / target, 1.0) if target else 0.0


def _progress(
    key: str, label: str, branch: str | None, acts: list, goals: list, clients=0, reached=0
):
    contacts = len(acts)
    disb = [a for a in acts if a.result == "desembolsado"]
    amount = float(sum(a.amount or 0 for a in disb))
    t_contacts = sum(g.target_contacts for g in goals)
    t_disb = sum(g.target_disbursements for g in goals)
    t_amount = float(sum(g.target_amount for g in goals))
    pct = (_ratio(contacts, t_contacts) + _ratio(len(disb), t_disb) + _ratio(amount, t_amount)) / 3
    return Progress(
        key=key,
        label=label,
        branch=branch,
        contacts=contacts,
        effective=sum(a.result in EFFECTIVE for a in acts),
        applications=sum(a.result in ("solicitud", "desembolsado") for a in acts),
        disbursements=len(disb),
        disbursed_amount=round(amount, 2),
        target_contacts=t_contacts,
        target_disbursements=t_disb,
        target_amount=round(t_amount, 2),
        pct=round(pct, 4),
        portfolio_clients=clients,
        portfolio_reached=reached,
    )


def progress(session: Session, scope: Scope, period: str | None) -> ProgressResponse:
    """Progress in a calendar month (YYYY-MM) or, by default, the last 30 days measured
    against the current month's goals (so the first days of a month are not empty)."""
    if period:
        start, end = _period_bounds(period)
        goal_period, label = period, period
    else:
        today = datetime.now(LIMA).replace(hour=0, minute=0, second=0, microsecond=0)
        start, end = today - timedelta(days=ROLLING_DAYS - 1), today + timedelta(days=1)
        goal_period, label = f"{today:%Y-%m}", f"últimos {ROLLING_DAYS} días"
    advisors_q = select(User).where(User.role == "asesor", User.active)
    if scope.role == "asesor":
        advisors_q = advisors_q.where(User.id == scope.user.id)
    else:
        advisors_q = advisors_q.where(User.branch.in_(scope.branches()))
    advisors = session.scalars(advisors_q.order_by(User.branch, User.full_name)).all()
    ids = [a.id for a in advisors]
    acts = session.scalars(
        select(ClientActivity).where(
            ClientActivity.advisor_id.in_(ids), ClientActivity.at >= start, ClientActivity.at < end
        )
    ).all()
    goals = session.scalars(
        select(Goal).where(Goal.advisor_id.in_(ids), Goal.period == goal_period)
    ).all()
    by_advisor_acts: dict[int, list] = defaultdict(list)
    for a in acts:
        by_advisor_acts[a.advisor_id].append(a)
    by_advisor_goals: dict[int, list] = defaultdict(list)
    for g in goals:
        by_advisor_goals[g.advisor_id].append(g)
    own: dict[int, set[str]] = defaultdict(set)
    for advisor_id, dni in session.execute(
        select(PortfolioClient.advisor_id, PortfolioClient.dni).where(
            PortfolioClient.advisor_id.in_(ids)
        )
    ):
        own[advisor_id].add(dni)

    advisor_rows = []
    for u in advisors:
        mine = by_advisor_acts[u.id]
        reached = len(own[u.id] & {a.dni for a in mine})
        advisor_rows.append(
            _progress(
                str(u.id),
                u.full_name,
                u.branch,
                mine,
                by_advisor_goals[u.id],
                len(own[u.id]),
                reached,
            )
        )

    team_rows = []
    if scope.role != "asesor":
        member = aliased(TeamMember)
        teams = session.execute(
            select(Team, member)
            .join(member, member.team_id == Team.id)
            .where(
                Team.branch.in_(scope.branches()),
                member.starts_on < end.date(),
                member.ends_on >= start.date(),
            )
        ).all()
        members: dict[int, tuple[Team, list]] = {}
        for team, membership in teams:
            members.setdefault(team.id, (team, []))[1].append(membership)
        for team, periods in members.values():
            users = {m.user_id for m in periods}
            team_acts = [
                a
                for u in users
                for a in by_advisor_acts[u]
                if any(
                    m.user_id == u and m.starts_on <= a.at.astimezone(LIMA).date() <= m.ends_on
                    for m in periods
                )
            ]
            team_rows.append(
                _progress(
                    f"team-{team.id}",
                    f"{team.name} · {team.branch}",
                    team.branch,
                    team_acts,
                    [g for u in users for g in by_advisor_goals[u]],
                )
            )

    branch_rows = []
    if scope.role == "jefe_zonal":
        for branch in sorted(scope.branches()):
            users = [u.id for u in advisors if u.branch == branch]
            branch_rows.append(
                _progress(
                    branch,
                    branch,
                    branch,
                    [a for u in users for a in by_advisor_acts[u]],
                    [g for u in users for g in by_advisor_goals[u]],
                    sum(len(own[u]) for u in users),
                    sum(len(own[u] & {a.dni for a in by_advisor_acts[u]}) for u in users),
                )
            )

    daily: dict[date, list] = defaultdict(list)
    for a in acts:
        daily[a.at.astimezone(LIMA).date()].append(a)
    points = [
        DailyPoint(
            day=day,
            contacts=len(items),
            disbursements=sum(a.result == "desembolsado" for a in items),
            disbursed_amount=round(
                float(sum(a.amount or 0 for a in items if a.result == "desembolsado")), 2
            ),
        )
        for day, items in sorted(daily.items())
    ]
    total = _progress(
        "total",
        "Total",
        None,
        list(acts),
        list(goals),
        sum(len(v) for v in own.values()),
        sum(r.portfolio_reached for r in advisor_rows),
    )
    return ProgressResponse(
        period=label,
        total=total,
        advisors=advisor_rows,
        teams=team_rows,
        branches=branch_rows,
        daily=points,
    )
