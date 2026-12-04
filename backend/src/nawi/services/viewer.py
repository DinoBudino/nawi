"""Who is asking: role, tienda, how many advisors it has and which zones are handed out today.

The assistant and the weekly plan use it so an advisor plans their own assigned zones, a
leader plans with the advisors the tienda really has, and the zonal head (no tienda of their
own) is not told about "tu tienda".
"""

from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import func, or_, select

from nawi.auth import Scope
from nawi.text import normalize

DEFAULT_ADVISORS = 2  # when the tienda's staff is unknown (no database, guest)


@dataclass(frozen=True)
class Viewer:
    role: str  # asesor | lider | jefe_zonal
    branch: str | None = None  # the user's own tienda (None for the zonal head)
    sede: str | None = None
    advisors_by_branch: dict[str, int] = field(default_factory=dict)
    # Zones handed out today -> who has them (advisor's name or "equipo <name>").
    assignees: dict[str, str] = field(default_factory=dict)

    @property
    def is_advisor(self) -> bool:
        return self.role == "asesor"

    @property
    def assigned(self) -> frozenset[str]:
        """An advisor's own zones (directly or through their team); empty for other roles."""
        return frozenset(self.assignees) if self.is_advisor else frozenset()

    def advisors_at(self, branch: str | None) -> int | None:
        """Advisors of that tienda, or None when unknown."""
        wanted = normalize(branch or self.branch or "")
        if not wanted:
            return None
        for name, count in self.advisors_by_branch.items():
            if normalize(name) == wanted or wanted in normalize(name):
                return count
        return None


def viewer_for(scope: Scope) -> Viewer:
    """The viewer for a signed-in user; without a database only the role and tienda are known."""
    from nawi.db import is_available, session_scope

    base = Viewer(role=scope.role, branch=scope.user.branch, sede=scope.user.sede)
    if not scope.user.id or not is_available():
        return base
    with session_scope() as session:
        return Viewer(
            role=base.role,
            branch=base.branch,
            sede=base.sede,
            advisors_by_branch=_advisors(session, scope),
            assignees=_assignees(session, scope),
        )


def _advisors(session, scope: Scope) -> dict[str, int]:
    from nawi.db.models import User

    rows = session.execute(
        select(User.branch, func.count())
        .where(User.role == "asesor", User.active, User.branch.in_(scope.branches()))
        .group_by(User.branch)
    )
    return {branch: count for branch, count in rows if branch}


def _assignees(session, scope: Scope) -> dict[str, str]:
    from nawi.db.models import Team, TeamMember, User, ZoneAssignment
    from nawi.services.pilot import LIMA

    today = datetime.now(LIMA).date()
    stmt = select(ZoneAssignment).where(
        ZoneAssignment.active,
        ZoneAssignment.branch.in_(scope.branches()),
        ZoneAssignment.starts_on <= today,
        ZoneAssignment.ends_on >= today,
    )
    if scope.role == "asesor":
        teams = select(TeamMember.team_id).where(
            TeamMember.user_id == scope.user.id,
            TeamMember.starts_on <= today,
            TeamMember.ends_on >= today,
        )
        stmt = stmt.where(
            or_(ZoneAssignment.advisor_id == scope.user.id, ZoneAssignment.team_id.in_(teams))
        )
    out: dict[str, str] = {}
    for row in session.scalars(stmt.order_by(ZoneAssignment.id)):
        if row.advisor_id:
            user = session.get(User, row.advisor_id)
            who = user.full_name if user else "un asesor"
        elif row.team_id:
            team = session.get(Team, row.team_id)
            who = _team_label(team.name) if team else "un equipo"
        else:
            continue
        # The zonal head sees every tienda: team names repeat across them ("Equipo A").
        label = f"{who} (tienda {row.branch})" if scope.role == "jefe_zonal" else who
        # A zone may be worked by several advisors or teams at once: name them all.
        out[row.h3] = f"{out[row.h3]}, {label}" if row.h3 in out else label
    return out


def _team_label(name: str) -> str:
    """ "equipo Norte", but "Equipo A" stays as it is (no "equipo Equipo A")."""
    return name if normalize(name).startswith("equipo") else f"equipo {name}"


MAX_ADVISORS = 20


def can_plan(viewer: Viewer | None) -> bool:
    """The weekly plan is the tienda leader's job: advisors receive zones, the zonal head
    oversees the tiendas. None (no role, e.g. the evaluation set) keeps the tool."""
    return viewer is None or viewer.role == "lider"


def plan_advisors(viewer: Viewer | None, branch: str | None, advisors: int | None) -> int:
    """Advisors the plan uses: the number asked for, else the tienda's real staff."""
    if advisors is None:
        advisors = (viewer.advisors_at(branch) if viewer else None) or DEFAULT_ADVISORS
    return max(1, min(advisors, MAX_ADVISORS))
