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
    Date,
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
    """A Caja Trujillo branch ("tienda"), grouped in sedes; the Sede Institucional is the pilot."""

    __tablename__ = "branches"
    __table_args__ = (
        CheckConstraint("NOT (is_pilot AND is_control)", name="pilot_xor_control"),
        {"schema": "core"},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    sede: Mapped[str | None] = mapped_column(Text)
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


class BusinessRegistry(Base):
    """An active SUNAT taxpayer in Trujillo, placed on the map from its written address.

    `geocode_level` says how the point was found (see `nawi.pipeline.sources.sunat_businesses`);
    the owner is only known for natural persons (RUC starting with 10).
    """

    __tablename__ = "business_registry"
    __table_args__ = {"schema": "core"}

    ruc: Mapped[str] = mapped_column(String(11), primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    owner_name: Mapped[str | None] = mapped_column(Text)
    is_natural_person: Mapped[bool] = mapped_column(default=False)
    address: Mapped[str] = mapped_column(Text)
    ubigeo: Mapped[str] = mapped_column(String(6))
    district: Mapped[str | None] = mapped_column(Text)
    geocode_level: Mapped[str] = mapped_column(String(20))
    h3: Mapped[str | None] = _cell_fk()
    lat: Mapped[float | None]
    lng: Mapped[float | None]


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
    action: Mapped[str | None] = mapped_column(Text)  # a product's capture action, if any
    description: Mapped[str] = mapped_column(Text, server_default="")
    criteria: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default="[]")
    priority: Mapped[int] = mapped_column(SmallInteger, server_default="50")
    active: Mapped[bool] = mapped_column(server_default="true")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


# ── app · people, assignments and the synthetic pilot portfolio ────────────
# Branches are referenced by name (not by id) because the pipeline rewrites core.branches.

ROLES = ("asesor", "lider", "jefe_zonal")
ACCOUNTING_STATUSES = ("vigente", "vencido", "judicial", "refinanciado", "cancelado")
ACTIVITY_RESULTS = (
    "contactado",
    "no_contesta",
    "interesado",
    "solicitud",
    "desembolsado",
    "rechazado",
)


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class User(Base):
    """Someone who signs in: business advisor, branch leader or zonal head."""

    __tablename__ = "users"
    __table_args__ = (CheckConstraint(_in("role", ROLES), name="known_role"), {"schema": "app"})

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(40), unique=True)
    full_name: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(12))
    branch: Mapped[str | None] = mapped_column(Text)  # tienda, for advisors and leaders
    sede: Mapped[str | None] = mapped_column(Text)
    supervisor_id: Mapped[int | None] = mapped_column(ForeignKey("app.users.id"))
    password_hash: Mapped[str] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(server_default="true")


class Team(Base):
    """A group of advisors in one branch, led by its branch leader."""

    __tablename__ = "teams"
    __table_args__ = {"schema": "app"}

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    branch: Mapped[str] = mapped_column(Text)
    leader_id: Mapped[int | None] = mapped_column(ForeignKey("app.users.id"))


class TeamMember(Base):
    __tablename__ = "team_members"
    __table_args__ = {"schema": "app"}

    team_id: Mapped[int] = mapped_column(
        ForeignKey("app.teams.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("app.users.id", ondelete="CASCADE"), primary_key=True
    )
    starts_on: Mapped[date] = mapped_column(Date, primary_key=True, server_default="1970-01-01")
    ends_on: Mapped[date] = mapped_column(Date, server_default="9999-12-31")


class ZoneAssignment(Base):
    """A zone handed by a branch leader to a team or to one advisor."""

    __tablename__ = "zone_assignments"
    __table_args__ = (
        CheckConstraint("team_id IS NOT NULL OR advisor_id IS NOT NULL", name="has_assignee"),
        {"schema": "app"},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    h3: Mapped[str] = _cell_fk()
    branch: Mapped[str] = mapped_column(Text)
    team_id: Mapped[int | None] = mapped_column(ForeignKey("app.teams.id", ondelete="CASCADE"))
    advisor_id: Mapped[int | None] = mapped_column(ForeignKey("app.users.id"))
    assigned_by: Mapped[int] = mapped_column(ForeignKey("app.users.id"))
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    active: Mapped[bool] = mapped_column(server_default="true")

    starts_on: Mapped[date] = mapped_column(Date, server_default="1970-01-01")
    ends_on: Mapped[date] = mapped_column(Date, server_default="9999-12-31")


class Goal(Base):
    """Monthly targets of one advisor, set by the branch leader."""

    __tablename__ = "goals"
    __table_args__ = {"schema": "app"}

    advisor_id: Mapped[int] = mapped_column(ForeignKey("app.users.id"), primary_key=True)
    period: Mapped[str] = mapped_column(String(7), primary_key=True)  # YYYY-MM
    target_contacts: Mapped[int]
    target_disbursements: Mapped[int]
    target_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))


class PortfolioClient(Base):
    """One loan of the synthetic pilot portfolio (Sede Institucional). Never real people."""

    __tablename__ = "portfolio_clients"
    __table_args__ = (
        CheckConstraint(_in("accounting_status", ACCOUNTING_STATUSES), name="known_status"),
        {"schema": "app"},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    operation: Mapped[str] = mapped_column(String(6), unique=True)
    dni: Mapped[str] = mapped_column(String(8), index=True)
    full_name: Mapped[str] = mapped_column(Text)
    phone: Mapped[str] = mapped_column(String(15))
    account_number: Mapped[str] = mapped_column(String(20))
    ledger_account: Mapped[str] = mapped_column(String(10))  # cuenta contable del crédito
    product: Mapped[str] = mapped_column(Text)
    disbursed_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    balance: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    balance_current: Mapped[Decimal] = mapped_column(Numeric(14, 2))  # vigente
    balance_overdue: Mapped[Decimal] = mapped_column(Numeric(14, 2))  # vencido
    balance_judicial: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    balance_refinanced: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    accounting_status: Mapped[str] = mapped_column(String(12))
    installment_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    interest_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2))  # TEA %
    disbursed_on: Mapped[date]
    term_installments: Mapped[int] = mapped_column(SmallInteger)
    installments_paid: Mapped[int] = mapped_column(SmallInteger)
    days_past_due: Mapped[int]
    cancelled_on: Mapped[date | None]
    advisor_id: Mapped[int | None] = mapped_column(ForeignKey("app.users.id"))
    branch: Mapped[str] = mapped_column(Text)
    sede: Mapped[str] = mapped_column(Text)
    h3: Mapped[str | None] = _cell_fk()
    lat: Mapped[float]
    lng: Mapped[float]
    is_synthetic: Mapped[bool] = mapped_column(server_default="true")


class RccDebtor(Base):
    """A person in the synthetic credit bureau (RCC), matched to the portfolio by DNI."""

    __tablename__ = "rcc_debtors"
    __table_args__ = {"schema": "app"}

    dni: Mapped[str] = mapped_column(String(8), primary_key=True)
    full_name: Mapped[str] = mapped_column(Text)
    phone: Mapped[str] = mapped_column(String(15))
    h3: Mapped[str | None] = _cell_fk()
    lat: Mapped[float]
    lng: Mapped[float]
    is_synthetic: Mapped[bool] = mapped_column(server_default="true")


class RccDebt(Base):
    """One debt of an RCC person with a lender, as of the report period."""

    __tablename__ = "rcc_debts"
    __table_args__ = {"schema": "app"}

    id: Mapped[int] = mapped_column(primary_key=True)
    dni: Mapped[str] = mapped_column(
        ForeignKey("app.rcc_debtors.dni", ondelete="CASCADE"), index=True
    )
    entity: Mapped[str] = mapped_column(Text)
    credit_type: Mapped[str] = mapped_column(Text)
    balance: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    rating: Mapped[str] = mapped_column(String(12))  # Normal, CPP, Deficiente, Dudoso, Pérdida
    days_past_due: Mapped[int]
    period: Mapped[str] = mapped_column(String(7))


class FieldBusiness(Base):
    """A business an advisor found in the field: informal ones, or the owner of a formal one.

    Public data has neither: SUNAT lists only formal businesses and names the owner only for
    natural persons. These records fill that gap as the pilot is used.
    """

    __tablename__ = "field_businesses"
    __table_args__ = {"schema": "app"}

    id: Mapped[int] = mapped_column(primary_key=True)
    h3: Mapped[str] = mapped_column(String(15), ForeignKey("core.cells.h3"), index=True)
    advisor_id: Mapped[int] = mapped_column(ForeignKey("app.users.id"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    name: Mapped[str] = mapped_column(Text)
    ruc: Mapped[str | None] = mapped_column(String(11), index=True)  # None: informal
    owner_name: Mapped[str | None] = mapped_column(Text)
    activity: Mapped[str | None] = mapped_column(Text)  # giro: bodega, taller…
    notes: Mapped[str | None] = mapped_column(Text)
    lat: Mapped[float | None]
    lng: Mapped[float | None]


class ClientActivity(Base):
    """A contact an advisor made with a person (client or prospect, by DNI) or with a
    business of a zone assigned to them (SUNAT RUC), and how it ended."""

    __tablename__ = "client_activities"
    __table_args__ = (
        CheckConstraint(_in("result", ACTIVITY_RESULTS), name="known_result"),
        CheckConstraint("(dni IS NOT NULL) <> (ruc IS NOT NULL)", name="person_or_business"),
        {"schema": "app"},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    dni: Mapped[str | None] = mapped_column(String(8), index=True)
    ruc: Mapped[str | None] = mapped_column(String(11), index=True)
    advisor_id: Mapped[int] = mapped_column(ForeignKey("app.users.id"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    channel: Mapped[str] = mapped_column(String(12))  # visita, llamada, whatsapp
    result: Mapped[str] = mapped_column(String(14))
    amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    notes: Mapped[str | None] = mapped_column(Text)
    h3: Mapped[str | None] = _cell_fk()
    is_synthetic: Mapped[bool] = mapped_column(server_default="false")
