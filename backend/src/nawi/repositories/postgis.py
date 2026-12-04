"""Repositories backed by PostGIS, filled by the pipeline (`analytics.predictions`)."""

from typing import Any

from sqlalchemy import Engine, Select, exists, func, select
from sqlalchemy.orm import Session

from nawi.db.models import Branch, Cell, CellFeatures, ModelRun, PortfolioCell, Prediction
from nawi.schemas import BranchOut, DataSource, Driver, ZoneExtras, ZoneRecord


def _zones_query() -> Select[Any]:
    latest_run = select(func.max(ModelRun.id)).scalar_subquery()
    return (
        select(
            Prediction,
            Cell.name,
            Cell.district,
            func.ST_Y(Cell.centroid).label("lat"),
            func.ST_X(Cell.centroid).label("lng"),
            CellFeatures.minutes_to_branch,
            CellFeatures.competitors,
            CellFeatures.population,
            CellFeatures.businesses,
            CellFeatures.extra,
        )
        .join(Cell, Cell.h3 == Prediction.h3)
        .outerjoin(CellFeatures, CellFeatures.h3 == Prediction.h3)
        .where(Prediction.run_id == latest_run)
    )


def _int(value: Any) -> int:
    return int(value or 0)


def _to_record(row: Any) -> ZoneRecord:
    p: Prediction = row.Prediction
    extra: dict[str, Any] = row.extra or {}
    return ZoneRecord(
        h3=p.h3,
        name=row.name or p.h3,
        district=row.district or "",
        lat=row.lat,
        lng=row.lng,
        minutes_to_branch=float(row.minutes_to_branch) if row.minutes_to_branch else None,
        competitors=row.competitors,
        potential_p10=_int(p.potential_p10),
        potential_p50=_int(p.potential_p50),
        potential_p90=_int(p.potential_p90),
        served=_int(p.served),
        gap=_int(p.gap),
        annual_margin=_int(p.annual_margin),
        is_profitable=bool(p.is_profitable),
        growth_score=float(p.growth_score or 0),
        inclusion_score=float(p.inclusion_score or 0),
        territory=extra.get("nearest_branch"),
        outline=extra.get("outline"),
        minutes_by_branch=extra.get("minutes_by_branch"),
        population=int(row.population) if row.population is not None else None,
        businesses=row.businesses,
    )


def _to_extras(row: Any) -> ZoneExtras:
    shap: dict[str, float] = row.Prediction.shap or {}
    extra: dict[str, Any] = row.extra or {}
    return ZoneExtras(
        population=int(row.population) if row.population is not None else None,
        businesses=row.businesses,
        drivers=[Driver(feature=f, contribution=c) for f, c in shap.items()],  # type: ignore[arg-type]
        income_per_capita=extra.get("income_per_capita"),
        years_of_education=extra.get("years_of_education"),
    )


class PostgisZoneRepository:
    source: DataSource = "database"

    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        with engine.connect() as conn:
            real_portfolio = conn.scalar(
                select(exists().where(PortfolioCell.is_synthetic.is_(False)))
            )
            params = conn.scalar(select(ModelRun.params).order_by(ModelRun.id.desc()).limit(1))
        # A run trained on public data declares synthetic=False; without that flag (or real
        # portfolio rows) the output is treated as synthetic.
        self.synthetic = not (real_portfolio or (params or {}).get("synthetic") is False)

    def records(self) -> list[ZoneRecord]:
        with Session(self.engine) as session:
            return [_to_record(row) for row in session.execute(_zones_query())]

    def get(self, h3: str) -> tuple[ZoneRecord, ZoneExtras] | None:
        with Session(self.engine) as session:
            row = session.execute(_zones_query().where(Prediction.h3 == h3)).first()
        return (_to_record(row), _to_extras(row)) if row else None

    def records_with_extras(self) -> list[tuple[ZoneRecord, ZoneExtras]]:
        with Session(self.engine) as session:
            return [(_to_record(r), _to_extras(r)) for r in session.execute(_zones_query())]


class PostgisBranchRepository:
    source: DataSource = "database"
    synthetic = False

    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def all(self) -> list[BranchOut]:
        stmt = select(
            Branch.name,
            func.ST_Y(Branch.geom).label("lat"),
            func.ST_X(Branch.geom).label("lng"),
            Branch.sede,
            Branch.is_pilot,
            Branch.is_control,
        ).order_by(Branch.name)
        with self.engine.connect() as conn:
            return [BranchOut(**r) for r in conn.execute(stmt).mappings()]
