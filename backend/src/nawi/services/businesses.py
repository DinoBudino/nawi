"""Formal businesses (SUNAT) placed in a zone, for the zone card's detail and download."""

import csv
import io
from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from nawi.db.models import BusinessRegistry
from nawi.schemas import BusinessesResponse, BusinessOut

LEVEL_LABELS = {
    "puerta_osm": "Puerta (OpenStreetMap)",
    "calle_urbanizacion": "Calle y urbanización",
    "calle": "Calle",
    "urbanizacion": "Urbanización",
    "google_calle": "Calle (Google)",
    "sin_ubicar": "Sin ubicar",
}
PRECISION = list(LEVEL_LABELS)  # most precise first


def zone_businesses(db: Session, h3: str) -> BusinessesResponse:
    rows = db.scalars(select(BusinessRegistry).where(BusinessRegistry.h3 == h3)).all()
    rows = sorted(rows, key=lambda r: (PRECISION.index(r.geocode_level), r.name))
    return BusinessesResponse(
        h3=h3,
        total=len(rows),
        by_level=dict(Counter(r.geocode_level for r in rows)),
        businesses=[
            BusinessOut(
                ruc=r.ruc,
                name=r.name,
                owner_name=r.owner_name,
                is_natural_person=r.is_natural_person,
                address=r.address,
                district=r.district,
                geocode_level=r.geocode_level,
                lat=r.lat,
                lng=r.lng,
            )
            for r in rows
        ],
    )


def to_csv(data: BusinessesResponse) -> str:
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";")
    out.write("# Fuente: padrón RUC de SUNAT (contribuyentes activos). Ubicación aproximada.\n")
    writer.writerow(
        ["RUC", "Nombre o razón social", "Dueño (solo RUC 10)", "Dirección", "Distrito",
         "Precisión", "Latitud", "Longitud"]
    )  # fmt: skip
    for b in data.businesses:
        writer.writerow(
            [b.ruc, b.name, b.owner_name or "", b.address, b.district or "",
             LEVEL_LABELS[b.geocode_level], b.lat or "", b.lng or ""]
        )  # fmt: skip
    return out.getvalue()
