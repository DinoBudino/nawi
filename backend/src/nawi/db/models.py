"""ORM models: the single source of truth for the database schema.

Schemas
-------
raw        Source data exactly as received (one table per source, added when each source
           is implemented).
core       Clean entities mapped onto the H3 grid.
analytics  Features, model runs and predictions.
app        Application usage (assistant conversations, field visits).

After changing a model, create a migration with
`uv run nawi db revision -m "describe the change"` and review it before committing.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from geoalchemy2 import Geometry
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    MetaData,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

SCHEMAS = ("raw", "core", "analytics", "app")

# Deterministic constraint names keep Alembic migrations stable.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map = {dict[str, Any]: JSONB}


def _cell_fk() -> Mapped[str]:
    return mapped_column(String(15), ForeignKey("core.cells.h3"), index=True)


# ── core ───────────────────────────────────────────────────────────────────


class Cell(Base):
    """One H3 hexagon of the Trujillo metropolitan grid."""

    __tablename__ = "cells"
    __table_args__ = {"schema": "core"}

    h3: Mapped[str] = mapped_column(String(15), primary_key=True)
    resolution: Mapped[int] = mapped_column(SmallInteger)
    name: Mapped[str | None] = mapped_column(Text)  # readable zone name, e.g. "Wichanzao N-3"
    district: Mapped[str | None] = mapped_column(Text)
    geom: Mapped[Any] = mapped_column(Geometry("POLYGON", srid=4326, spatial_index=True))
    centroid: Mapped[Any] = mapped_column(Geometry("POINT", srid=4326, spatial_index=False))


class Branch(Base):
    """A Caja Trujillo branch ("agencia"); five of them form the pilot."""

    __tablename__ = "branches"
    __table_args__ = (
        CheckConstraint("NOT (is_pilot AND is_control)", name="pilot_xor_control"),
        {"schema": "core"},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    is_pilot: Mapped[bool] = mapped_column(default=False)
    is_control: Mapped[bool] = mapped_column(default=False)
    h3: Mapped[str | None] = _cell_fk()
    geom: Mapped[Any] = mapped_column(Geometry("POINT", srid=4326))


class Competitor(Base):
    """Financial-institution office (SBS registry)."""

    __tablename__ = "competitors"
    __table_args__ = {"schema": "core"}

    id: Mapped[int] = mapped_column(primary_key=True)
    institution: Mapped[str] = mapped_column(Text)
    kind: Mapped[str | None] = mapped_column(Text)
    h3: Mapped[str | None] = _cell_fk()
    geom: Mapped[Any] = mapped_column(Geometry("POINT", srid=4326))


class Business(Base):
    """Business location from OpenStreetMap or the SUNAT taxpayer registry."""

    __tablename__ = "businesses"
    __table_args__ = (
        CheckConstraint("source IN ('osm', 'sunat')", name="known_source"),
        {"schema": "core"},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(10))
    category: Mapped[str | None] = mapped_column(Text)
    h3: Mapped[str | None] = _cell_fk()
    geom: Mapped[Any | None] = mapped_column(Geometry("POINT", srid=4326))


class PortfolioCell(Base):
    """Portfolio aggregated per cell. Rows below the k-anonymity threshold are never stored."""

    __tablename__ = "portfolio_cells"
    __table_args__ = (
        CheckConstraint("customers >= 10", name="k_anonymity"),
        {"schema": "core"},
    )

    h3: Mapped[str] = mapped_column(String(15), ForeignKey("core.cells.h3"), primary_key=True)
    customers: Mapped[int]
    total_balance: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    delinquency_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    is_synthetic: Mapped[bool] = mapped_column(default=True)


# ── analytics ──────────────────────────────────────────────────────────────


class CellFeatures(Base):
    """Model inputs per cell."""

    __tablename__ = "cell_features"
    __table_args__ = {"schema": "analytics"}

    h3: Mapped[str] = mapped_column(String(15), ForeignKey("core.cells.h3"), primary_key=True)
    population: Mapped[Decimal | None] = mapped_column(Numeric)
    buildings: Mapped[int | None]
    businesses: Mapped[int | None]
    competitors: Mapped[int | None]
    minutes_to_branch: Mapped[Decimal | None] = mapped_column(Numeric)
    extra: Mapped[dict[str, Any] | None]


class ModelRun(Base):
    """One training run, with its parameters and validation metrics."""

    __tablename__ = "model_runs"
    __table_args__ = {"schema": "analytics"}

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    version: Mapped[str] = mapped_column(Text)
    params: Mapped[dict[str, Any] | None]
    metrics: Mapped[dict[str, Any] | None]


class Prediction(Base):
    """Model output per cell and run: potential, gap, profitability and explanation."""

    __tablename__ = "predictions"
    __table_args__ = {"schema": "analytics"}

    run_id: Mapped[int] = mapped_column(
        ForeignKey("analytics.model_runs.id", ondelete="CASCADE"), primary_key=True
    )
    h3: Mapped[str] = mapped_column(String(15), ForeignKey("core.cells.h3"), primary_key=True)
    potential_p10: Mapped[Decimal | None] = mapped_column(Numeric)
    potential_p50: Mapped[Decimal | None] = mapped_column(Numeric)
    potential_p90: Mapped[Decimal | None] = mapped_column(Numeric)
    served: Mapped[int | None]
    gap: Mapped[Decimal | None] = mapped_column(Numeric)
    annual_margin: Mapped[Decimal | None] = mapped_column(Numeric)
    is_profitable: Mapped[bool | None]
    growth_score: Mapped[Decimal | None] = mapped_column(Numeric)
    inclusion_score: Mapped[Decimal | None] = mapped_column(Numeric)
    shap: Mapped[dict[str, Any] | None]  # {feature: contribution}, see schemas.DriverFeature


# ── app ────────────────────────────────────────────────────────────────────


class Conversation(Base):
    """An assistant exchange, kept for auditing what the agent answered."""

    __tablename__ = "conversations"
    __table_args__ = {"schema": "app"}

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    user_name: Mapped[str | None] = mapped_column(Text)
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str | None] = mapped_column(Text)
    tool_calls: Mapped[dict[str, Any] | None]


class Visit(Base):
    """Field visit by a loan officer. Next stage: empty during the hackathon."""

    __tablename__ = "visits"
    __table_args__ = (
        CheckConstraint(
            "outcome IN ('interested', 'application', 'not_interested')", name="known_outcome"
        ),
        {"schema": "app"},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    visited_on: Mapped[date]
    officer: Mapped[str | None] = mapped_column(Text)
    h3: Mapped[str | None] = _cell_fk()
    outcome: Mapped[str | None] = mapped_column(String(20))


class CatalogItemRow(Base):
    """A product or capture action the Caja offers, with the zone criteria it applies to."""

    __tablename__ = "catalog_items"
    __table_args__ = (
        CheckConstraint("kind IN ('product', 'action')", name="known_kind"),
        {"schema": "app"},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(10))
    name: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text, server_default="")
    criteria: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default="[]")
    priority: Mapped[int] = mapped_column(SmallInteger, server_default="50")
    active: Mapped[bool] = mapped_column(server_default="true")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
