"""Write placed businesses to `core.business_registry`."""

from __future__ import annotations

import math

import h3
import pandas as pd
from sqlalchemy import Engine, delete, insert, select

from nawi.db.models import BusinessRegistry, Cell

RESOLUTION = 8


def _cell(lat, lng, known: set[str]) -> str | None:
    if lat is None or lng is None or (isinstance(lat, float) and math.isnan(lat)):
        return None
    cell = h3.latlng_to_cell(float(lat), float(lng), RESOLUTION)
    return cell if cell in known else None


def _none(value):
    return None if value is None or (isinstance(value, float) and math.isnan(value)) else value


def load_registry(engine: Engine, df: pd.DataFrame) -> int:
    """Replace the registry with `df` (one row per RUC). Returns rows written."""
    with engine.begin() as conn:
        known = set(conn.scalars(select(Cell.h3)))
        rows = [
            {
                "ruc": r.ruc,
                "name": r.name,
                "owner_name": r.name if r.is_natural_person else None,
                "is_natural_person": bool(r.is_natural_person),
                "address": r.address,
                "ubigeo": r.ubigeo,
                "district": r.district or None,
                "geocode_level": r.geocode_level,
                "h3": _cell(_none(r.lat), _none(r.lng), known),
                "lat": _none(r.lat),
                "lng": _none(r.lng),
            }
            for r in df.drop_duplicates("ruc").itertuples(index=False)
        ]
        conn.execute(delete(BusinessRegistry))
        for start in range(0, len(rows), 5_000):
            conn.execute(insert(BusinessRegistry), rows[start : start + 5_000])
    return len(rows)
