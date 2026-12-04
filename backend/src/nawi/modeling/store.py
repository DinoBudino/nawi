"""Read the processed inputs and write model results to PostGIS."""

import pickle
from pathlib import Path
from typing import Any

import geopandas as gpd
import h3
import pandas as pd
from geoalchemy2.shape import from_shape
from shapely.geometry import Polygon
from sqlalchemy import Engine, delete, insert
from sqlalchemy.dialects.postgresql import insert as pg_insert

from nawi.db.models import Branch, Cell, CellFeatures, ModelRun, Prediction
from nawi.geo.branches import TRUJILLO_BRANCHES
from nawi.geo.grid import to_centroid, to_polygon

CELLS_FILE = "cells.parquet"
MODEL_FILE = "models/potential.pkl"
LOCATED_FILE = "sunat_businesses_trujillo.parquet"
LOCATED_FILE_COLUMNS = ["ubigeo", "geocode_level", "lat", "lng"]


def load_inputs(processed: Path) -> dict[str, Any]:
    return {
        "districts": gpd.read_parquet(processed / "districts.parquet"),
        "offices": pd.read_parquet(processed / "sbs_offices.parquet"),
        "taxpayers": pd.read_parquet(processed / "sunat_taxpayers_by_district.parquet"),
        "meta": pd.read_parquet(processed / "meta_population_trujillo.parquet"),
        "buildings": pd.read_parquet(processed / "open_buildings_trujillo.parquet"),
        "osm": pd.read_parquet(processed / "osm_points_trujillo.parquet"),
        # SUNAT businesses placed from their address (optional: `nawi businesses locate`).
        "located": (
            pd.read_parquet(processed / LOCATED_FILE, columns=LOCATED_FILE_COLUMNS)
            if (processed / LOCATED_FILE).exists()
            else None
        ),
    }


def save_model(model: Any, processed: Path) -> None:
    path = processed / MODEL_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pickle.dumps(model))


def load_model(processed: Path) -> Any:
    return pickle.loads((processed / MODEL_FILE).read_bytes())  # our own file, not user input


def _num(value: Any) -> float | None:
    return None if pd.isna(value) else float(value)


def _outline(cell: Any) -> list[list[float]] | None:
    """The coastal outline as plain lists (a parquet round trip turns it into numpy arrays)."""
    outline = getattr(cell, "outline", None)
    if outline is None or (isinstance(outline, float) and pd.isna(outline)) or len(outline) == 0:
        return None
    return [[float(x), float(y)] for x, y in outline]


def _shape(cell: Any) -> Polygon:
    """The hexagon, clipped at the coast when the pipeline computed a land outline."""
    outline = _outline(cell)
    return Polygon(outline) if outline else to_polygon(cell.h3)


def write_cells(engine: Engine, cells: pd.DataFrame, names: pd.Series | None = None) -> None:
    """Upsert the cells (geometry, district, name) and their features."""
    cell_rows = [
        {
            "h3": c.h3,
            "resolution": h3.get_resolution(c.h3),
            "district": str(c.district).title(),
            "name": None if names is None else names.get(i),
            "geom": from_shape(_shape(c), srid=4326),
            "centroid": from_shape(to_centroid(c.h3), srid=4326),
        }
        for i, c in cells.iterrows()
    ]
    upsert = pg_insert(Cell).values(cell_rows)
    upsert = upsert.on_conflict_do_update(
        index_elements=[Cell.h3],
        set_={
            "district": upsert.excluded.district,
            "geom": upsert.excluded.geom,
            "centroid": upsert.excluded.centroid,
            **({"name": upsert.excluded.name} if names is not None else {}),
        },
    )
    feature_rows = [
        {
            "h3": c.h3,
            "population": round(float(c.population), 1),
            "buildings": int(c.buildings),
            "businesses": int(c.businesses),
            "competitors": int(c.competitors),
            "minutes_to_branch": round(float(c.minutes_to_branch), 1),
            "extra": {
                "income_per_capita": _num(c.income_per_capita),
                "years_of_education": _num(c.years_of_education),
                "taxpayers": round(float(c.taxpayers), 1),
                "osm_businesses": int(c.osm_businesses),
                "built_area_m2": round(float(c.built_area_m2)),
                "financial_km": round(float(c.financial_km), 2),
                "financial_access": round(float(c.financial_access), 3),
                "nearest_branch": c.nearest_branch,
                "minutes_by_branch": getattr(c, "minutes_by_branch", None),
                "ubigeo": c.ubigeo,
                "land_share": round(float(getattr(c, "land_share", 1.0)), 3),
                # (lng, lat) of the cell clipped at the coast; absent for inland cells.
                "outline": _outline(c),
            },
        }
        for c in cells.itertuples()
    ]
    features = pg_insert(CellFeatures).values(feature_rows)
    features = features.on_conflict_do_update(
        index_elements=[CellFeatures.h3],
        set_={k: getattr(features.excluded, k) for k in feature_rows[0] if k != "h3"},
    )
    with engine.begin() as conn:
        conn.execute(upsert)
        conn.execute(features)


def write_branches(engine: Engine) -> int:
    with engine.begin() as conn:
        known = {r[0] for r in conn.execute(Cell.__table__.select().with_only_columns(Cell.h3))}
        conn.execute(delete(Branch))
        conn.execute(
            insert(Branch),
            [
                {
                    "name": b.name,
                    "sede": b.sede,
                    "is_pilot": b.is_pilot,
                    "is_control": b.is_control,
                    "h3": cell if (cell := h3.latlng_to_cell(b.lat, b.lng, 8)) in known else None,
                    "geom": f"SRID=4326;POINT({b.lng} {b.lat})",
                }
                for b in TRUJILLO_BRANCHES
            ],
        )
    return len(TRUJILLO_BRANCHES)


def write_run(engine: Engine, version: str, params: dict, metrics: dict) -> int:
    with engine.begin() as conn:
        return int(
            conn.execute(
                insert(ModelRun)
                .values(version=version, params=params, metrics=metrics)
                .returning(ModelRun.id)
            ).scalar_one()
        )


def write_predictions(engine: Engine, run_id: int, scored: pd.DataFrame) -> int:
    rows = [
        {
            "run_id": run_id,
            "h3": r.h3,
            "potential_p10": float(r.potential_p10),
            "potential_p50": float(r.potential_p50),
            "potential_p90": float(r.potential_p90),
            "served": int(r.served),
            "gap": float(r.gap),
            "annual_margin": float(r.annual_margin),
            "is_profitable": bool(r.is_profitable),
            "growth_score": float(r.growth_score),
            "inclusion_score": float(r.inclusion_score),
            "shap": r.shap,
        }
        for r in scored.itertuples()
    ]
    with engine.begin() as conn:
        conn.execute(delete(Prediction).where(Prediction.run_id == run_id))
        conn.execute(insert(Prediction), rows)
    return len(rows)
