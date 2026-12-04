"""Synthetic pilot portfolio and the RCC prospects around it."""

from typing import Annotated

from fastapi import APIRouter, Query

from nawi.api.deps import DbDep, ScopeDep, require_role
from nawi.schemas import (
    ClientDetailResponse,
    PortfolioFilters,
    PortfolioResponse,
    ProspectDetailResponse,
    ProspectsResponse,
)
from nawi.services import pilot

router = APIRouter(tags=["portfolio"])
# Advisors work their own portfolio and assigned zones; prospects are for leaders and zonal heads.
NOT_ADVISOR = [require_role("jefe_zonal")]


@router.get("/portfolio", dependencies=[require_role("lider", "asesor")])
def portfolio(
    db: DbDep, scope: ScopeDep, filters: Annotated[PortfolioFilters, Query()]
) -> PortfolioResponse:
    """Clients of the portfolio the user may see, with the portfolio-only filters."""
    return pilot.list_portfolio(db, scope, filters)


@router.get("/portfolio/{operation}", dependencies=[require_role("lider", "asesor")])
def client(operation: str, db: DbDep, scope: ScopeDep) -> ClientDetailResponse:
    return pilot.client_detail(db, scope, operation)


@router.get("/prospects", dependencies=NOT_ADVISOR)
def prospects(
    db: DbDep,
    scope: ScopeDep,
    h3: str | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ProspectsResponse:
    """People in the RCC who are not clients and have a good rating, in the user's zones."""
    return pilot.list_prospects(db, scope, h3, limit, offset)


@router.get("/prospects/{dni}", dependencies=NOT_ADVISOR)
def prospect(dni: str, db: DbDep, scope: ScopeDep) -> ProspectDetailResponse:
    return pilot.prospect_detail(db, scope, dni)
