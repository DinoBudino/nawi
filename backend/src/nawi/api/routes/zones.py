from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Path, Query
from fastapi.responses import Response

from nawi.api.deps import DbDep, ReposDep, ScopeDep
from nawi.schemas import (
    MAX_TRAVEL_MINUTES,
    ActivityOut,
    BusinessesResponse,
    FieldBusinessIn,
    FieldBusinessOut,
    RankingPage,
    RankingPageRequest,
    UnplacedBusinessesResponse,
    ZoneDetailResponse,
    ZoneFilters,
    ZonesResponse,
)
from nawi.services import businesses as business_service
from nawi.services import pilot
from nawi.services import zones as zone_service

router = APIRouter(prefix="/zones", tags=["zones"])

Branch = Annotated[
    str | None,
    Query(max_length=80, description="Branch the minutes are measured from (default: nearest)"),
]
InclusionWeight = Annotated[
    float, Query(ge=0, le=1, description="0 = prioritise growth, 1 = prioritise inclusion")
]


@router.get("")
def list_zones(
    repos: ReposDep,
    inclusion_weight: InclusionWeight = 0,
    max_minutes: Annotated[
        float | None, Query(gt=0, le=MAX_TRAVEL_MINUTES, description="Max minutes to branch")
    ] = None,
    only_profitable: bool = True,
    limit: Annotated[int | None, Query(gt=0, le=MAX_TRAVEL_MINUTES)] = None,
    query: Annotated[
        str | None,
        Query(min_length=1, max_length=80, description="Zone name or district, accents ignored"),
    ] = None,
    branch: Branch = None,
) -> ZonesResponse:
    """Prioritised zones (demo data until the model has written predictions)."""
    filters = ZoneFilters(
        query=query,
        branch=branch,
        inclusion_weight=inclusion_weight,
        max_minutes=max_minutes,
        only_profitable=only_profitable,
        limit=limit,
    )
    return zone_service.list_zones(repos.zones, filters)


@router.post("/ranking", response_model=RankingPage)
def ranking_page(request: RankingPageRequest, repos: ReposDep) -> RankingPage:
    return zone_service.ranking_page(repos.zones, request)


@router.get("/{h3}")
def get_zone(
    h3: str, repos: ReposDep, inclusion_weight: InclusionWeight = 0, branch: Branch = None
) -> ZoneDetailResponse:
    """Everything shown in a zone's card, including the explanation of its score."""
    zone = zone_service.get_zone(
        repos.zones, h3, inclusion_weight, branch, catalog=repos.catalog.all()
    )
    if zone is None:
        raise HTTPException(status_code=404, detail=f"Zone {h3} has no score")
    return ZoneDetailResponse(source=repos.zones.source, synthetic=repos.zones.synthetic, zone=zone)


H3_CELL = Annotated[str, Path(pattern=r"^[0-9a-f]{15}$")]


@router.get("/{h3}/businesses", response_model=BusinessesResponse)
def zone_businesses(
    h3: H3_CELL,
    db: DbDep,
    repos: ReposDep,
    scope: ScopeDep,
    format: Annotated[Literal["json", "csv"], Query()] = "json",
):
    """Active SUNAT businesses placed in the zone, with address and (RUC 10) owner."""
    if repos.zones.get(h3) is None:
        raise HTTPException(403, "Zona fuera de tu ámbito")
    data = business_service.zone_businesses(
        db, h3, can_record=pilot.can_record_in_zone(db, scope, h3)
    )
    if format == "csv":
        return Response(
            "﻿" + business_service.to_csv(data),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="negocios-{h3}.csv"'},
        )
    return data


@router.get("/{h3}/businesses/{ruc}/activities")
def business_activities(
    h3: H3_CELL,
    ruc: Annotated[str, Path(pattern=r"^\d{11}$")],
    db: DbDep,
    repos: ReposDep,
) -> list[ActivityOut]:
    """Activities advisors recorded with one business of the zone, newest first."""
    if repos.zones.get(h3) is None:
        raise HTTPException(403, "Zona fuera de tu ámbito")
    return pilot.business_activities(db, h3, ruc)


@router.get("/{h3}/unplaced-businesses", response_model=UnplacedBusinessesResponse)
def unplaced_businesses(
    h3: H3_CELL,
    db: DbDep,
    repos: ReposDep,
    format: Annotated[Literal["json", "csv"], Query()] = "json",
):
    """Businesses of the zone's district whose address could not be placed on the map."""
    if repos.zones.get(h3) is None:
        raise HTTPException(403, "Zona fuera de tu ámbito")
    data = business_service.district_unplaced(db, h3)
    if format == "csv":
        return Response(
            "﻿" + business_service.unplaced_to_csv(data),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="sin-ubicar-{h3}.csv"'},
        )
    return data


@router.post("/{h3}/field-businesses", status_code=201)
def record_field_business(
    h3: H3_CELL, body: FieldBusinessIn, db: DbDep, scope: ScopeDep, repos: ReposDep
) -> FieldBusinessOut:
    """A business found in the field: informal (no RUC), or the owner of a formal one."""
    if repos.zones.get(h3) is None:
        raise HTTPException(403, "Zona fuera de tu ámbito")
    return business_service.record_field_business(db, scope, h3, body)


@router.delete("/field-businesses/{record_id}", status_code=204)
def delete_field_business(record_id: int, db: DbDep, scope: ScopeDep) -> None:
    business_service.delete_field_business(db, scope, record_id)
