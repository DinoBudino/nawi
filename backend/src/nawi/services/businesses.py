"""Formal businesses (SUNAT) placed in a zone, for the zone card's detail and download."""

import csv
import io
from collections import Counter
from datetime import UTC, datetime

import h3 as h3lib
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from nawi.auth.scope import Scope
from nawi.db.models import (
    BusinessRegistry,
    Cell,
    CellFeatures,
    ClientActivity,
    FieldBusiness,
    User,
)
from nawi.schemas import (
    BusinessesEstimate,
    BusinessesResponse,
    BusinessLastActivity,
    BusinessOut,
    FieldBusinessIn,
    FieldBusinessOut,
    UnplacedBusinessesResponse,
)

LEVEL_LABELS = {
    "puerta_osm": "Puerta (OpenStreetMap)",
    "calle_urbanizacion": "Calle y urbanización",
    "calle": "Calle",
    "urbanizacion": "Urbanización",
    "google_calle": "Calle (Google)",
    "sin_ubicar": "Sin ubicar",
}
PRECISION = list(LEVEL_LABELS)  # most precise first


def _business_out(
    r: BusinessRegistry,
    owners: dict[str, str],
    last: dict[str, BusinessLastActivity] | None = None,
) -> BusinessOut:
    return BusinessOut(
        last_activity=(last or {}).get(r.ruc),
        ruc=r.ruc,
        name=r.name,
        owner_name=r.owner_name or owners.get(r.ruc),
        owner_source="sunat" if r.owner_name else ("campo" if r.ruc in owners else None),
        is_natural_person=r.is_natural_person,
        address=r.address,
        district=r.district,
        geocode_level=r.geocode_level,
        lat=r.lat,
        lng=r.lng,
    )


def _district(db: Session, h3: str) -> str | None:
    return db.scalar(select(Cell.district).where(Cell.h3 == h3))


def _unplaced(district: str | None):
    return (BusinessRegistry.geocode_level == "sin_ubicar") & (
        BusinessRegistry.district == district
    )


def _approximate_share(db: Session, h3: str) -> float:
    """Businesses placed only at an urbanización centre, shared by a cell and its neighbours.

    Mirrors `modeling.cells.spread_by_location`: each one counts 1/n for every known cell
    of the ring around the cell its centre fell in.
    """
    near = list(h3lib.grid_disk(h3, 1))
    known = set(db.scalars(select(Cell.h3).where(Cell.h3.in_(h3lib.grid_disk(h3, 2)))))
    counts = db.execute(
        select(BusinessRegistry.h3, func.count())
        .where(BusinessRegistry.geocode_level == "urbanizacion", BusinessRegistry.h3.in_(near))
        .group_by(BusinessRegistry.h3)
    ).all()
    share = 0.0
    for cell, count in counts:
        ring = [c for c in h3lib.grid_disk(cell, 1) if c in known]
        if h3 in ring:
            share += count / len(ring)
    return share


def _estimate(db: Session, h3: str, located: int) -> BusinessesEstimate | None:
    features = db.get(CellFeatures, h3)
    if features is None or features.businesses is None:
        return None
    extra = features.extra or {}
    osm = round(float(extra.get("osm_businesses") or 0))
    taxpayers = float(extra.get("taxpayers") or features.businesses - osm)
    approximate = _approximate_share(db, h3)
    return BusinessesEstimate(
        estimate=features.businesses,
        located=located,
        approximate=round(approximate, 1),
        # The rest of the SUNAT figure: the district's unplaced businesses, by buildings.
        unplaced=round(max(0.0, taxpayers - located - approximate), 1),
        osm=osm,
    )


def _last_activities(db: Session, h3: str) -> dict[str, BusinessLastActivity]:
    """The latest activity (and how many) recorded with each business of the zone."""
    rows = db.execute(
        select(ClientActivity, User.full_name)
        .join(User, User.id == ClientActivity.advisor_id)
        .where(ClientActivity.h3 == h3, ClientActivity.ruc.is_not(None))
        .order_by(ClientActivity.at)
    ).all()
    counts = Counter(a.ruc for a, _ in rows)
    return {
        a.ruc: BusinessLastActivity(
            advisor_name=name, result=a.result, at=a.at, count=counts[a.ruc]
        )
        for a, name in rows  # ordered by date: the latest one wins
    }


def zone_businesses(db: Session, h3: str, can_record: bool = False) -> BusinessesResponse:
    rows = db.scalars(select(BusinessRegistry).where(BusinessRegistry.h3 == h3)).all()
    rows = sorted(rows, key=lambda r: (PRECISION.index(r.geocode_level), r.name))
    field = field_businesses(db, h3)
    owners = {f.ruc: f.owner_name for f in reversed(field) if f.ruc and f.owner_name}
    owners |= _field_owners(db, [r.ruc for r in rows if not r.owner_name])
    district = _district(db, h3)
    unplaced = db.scalar(select(func.count()).where(_unplaced(district))) if district else 0
    last = _last_activities(db, h3)
    return BusinessesResponse(
        h3=h3,
        total=len(rows),
        by_level=dict(Counter(r.geocode_level for r in rows)),
        estimate=_estimate(
            db, h3, sum(r.geocode_level not in ("urbanizacion", "sin_ubicar") for r in rows)
        ),
        field=field,
        district=district,
        unplaced_in_district=unplaced or 0,
        can_record=can_record,
        businesses=[_business_out(r, owners, last) for r in rows],
    )


def district_unplaced(db: Session, h3: str) -> UnplacedBusinessesResponse:
    """The zone's district businesses that OSM could not place: they may be anywhere in it."""
    cell = db.get(Cell, h3)
    if cell is None:
        raise HTTPException(404, "Zona no encontrada")
    district = cell.district
    rows = (
        db.scalars(
            select(BusinessRegistry).where(_unplaced(district)).order_by(BusinessRegistry.name)
        ).all()
        if district
        else []
    )
    owners = _field_owners(db, [r.ruc for r in rows if not r.owner_name])
    return UnplacedBusinessesResponse(
        district=district,
        total=len(rows),
        businesses=[_business_out(r, owners) for r in rows],
    )


def unplaced_to_csv(data: UnplacedBusinessesResponse) -> str:
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";")
    out.write(
        f"# Negocios activos de {data.district or 'este distrito'} (padrón RUC de SUNAT) cuya "
        "dirección no se pudo ubicar en el mapa.\n"
    )
    writer.writerow(["RUC", "Nombre o razón social", "Dueño", "Fuente del dueño", "Dirección"])
    for b in data.businesses:
        writer.writerow([b.ruc, b.name, b.owner_name or "", b.owner_source or "", b.address])
    return out.getvalue()


def _field_owners(db: Session, rucs: list[str]) -> dict[str, str]:
    """Owners recorded in the field for these RUCs (the latest record wins)."""
    if not rucs:
        return {}
    rows = db.execute(
        select(FieldBusiness.ruc, FieldBusiness.owner_name)
        .where(FieldBusiness.ruc.in_(rucs), FieldBusiness.owner_name.is_not(None))
        .order_by(FieldBusiness.at)
    ).all()
    return {ruc: owner for ruc, owner in rows}


def _field_out(row: FieldBusiness, advisor: str) -> FieldBusinessOut:
    return FieldBusinessOut(
        id=row.id,
        name=row.name,
        ruc=row.ruc,
        is_formal=row.ruc is not None,
        owner_name=row.owner_name,
        activity=row.activity,
        notes=row.notes,
        advisor_name=advisor,
        at=row.at,
        lat=row.lat,
        lng=row.lng,
    )


def field_businesses(db: Session, h3: str) -> list[FieldBusinessOut]:
    rows = db.execute(
        select(FieldBusiness, User.full_name)
        .join(User, User.id == FieldBusiness.advisor_id)
        .where(FieldBusiness.h3 == h3)
        .order_by(FieldBusiness.at.desc())
    ).all()
    return [_field_out(row, name) for row, name in rows]


def _clean(text: str | None) -> str | None:
    text = " ".join((text or "").split())
    return text or None


def record_field_business(
    db: Session, scope: Scope, h3: str, body: FieldBusinessIn
) -> FieldBusinessOut:
    """An advisor or leader records a business found in a zone (informal, or a known owner)."""
    if scope.role not in ("asesor", "lider"):
        raise HTTPException(403, "Solo asesores y líderes registran negocios en campo")
    if db.get(Cell, h3) is None:
        raise HTTPException(404, "Zona no encontrada")
    if (body.lat is None) != (body.lng is None):
        raise HTTPException(422, "Indica latitud y longitud, o ninguna")
    if body.lat is not None and h3lib.latlng_to_cell(body.lat, body.lng, 8) != h3:
        raise HTTPException(422, "La ubicación no cae dentro de esta zona")
    row = FieldBusiness(
        h3=h3,
        advisor_id=scope.user.id,
        at=datetime.now(UTC),
        name=_clean(body.name) or body.name,
        ruc=body.ruc,
        owner_name=_clean(body.owner_name),
        activity=_clean(body.activity),
        notes=_clean(body.notes),
        lat=body.lat,
        lng=body.lng,
    )
    db.add(row)
    db.flush()
    return _field_out(row, scope.user.full_name)


def delete_field_business(db: Session, scope: Scope, record_id: int) -> None:
    """The author removes their own record; a leader, any record of their branch."""
    row = db.get(FieldBusiness, record_id)
    if row is None:
        raise HTTPException(404, "Registro no encontrado")
    author = db.get(User, row.advisor_id)
    own = row.advisor_id == scope.user.id
    leads = scope.role == "lider" and author is not None and author.branch == scope.user.branch
    if not (own or leads):
        raise HTTPException(403, "Solo quien lo registró o su líder puede borrarlo")
    db.delete(row)


def to_csv(data: BusinessesResponse) -> str:
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";")
    out.write("# Fuente: padrón RUC de SUNAT (contribuyentes activos). Ubicación aproximada.\n")
    writer.writerow(
        ["RUC", "Nombre o razón social", "Dueño", "Fuente del dueño", "Dirección", "Distrito",
         "Precisión", "Latitud", "Longitud"]
    )  # fmt: skip
    for b in data.businesses:
        writer.writerow(
            [b.ruc, b.name, b.owner_name or "", b.owner_source or "", b.address,
             b.district or "", LEVEL_LABELS[b.geocode_level], b.lat or "", b.lng or ""]
        )  # fmt: skip
    if data.field:
        out.write("\n# Registrados en campo por los asesores\n")
        writer.writerow(
            ["RUC (vacío = informal)", "Nombre", "Dueño o encargado", "Giro", "Notas",
             "Registrado por", "Fecha", "Latitud", "Longitud"]
        )  # fmt: skip
        for f in data.field:
            writer.writerow(
                [f.ruc or "", f.name, f.owner_name or "", f.activity or "", f.notes or "",
                 f.advisor_name, f.at.date().isoformat(), f.lat or "", f.lng or ""]
            )  # fmt: skip
    return out.getvalue()
