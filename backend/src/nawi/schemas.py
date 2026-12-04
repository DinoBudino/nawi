"""Pydantic models shared by the API, the repositories, the services and the agent.

Mirrored in `frontend/src/api/types.ts`: keep both in sync.
"""

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

DataSource = Literal["demo", "database"]

# Longest trip an advisor makes from the branch (2 h 30 min); the travel-time filter caps here.
MAX_TRAVEL_MINUTES = 150

# Feature keys used in model explanations. The frontend maps them to Spanish labels.
DriverFeature = Literal[
    "population_density",
    "unbanked_businesses",
    "competitor_offices",
    "minutes_to_branch",
    "delinquency_rate",
    "built_up_growth",
    # Features of the demand model trained on SBS loans (nawi.modeling.potential)
    "income_per_capita",
    "years_of_education",
    "formal_businesses",
]


class Driver(BaseModel):
    """Contribution of one feature to a zone's score (SHAP value)."""

    feature: DriverFeature
    contribution: float  # positive raises the score, negative lowers it


class ZoneRecord(BaseModel):
    """A scored H3 cell as stored: what repositories return."""

    h3: str
    name: str
    district: str
    lat: float
    lng: float
    minutes_to_branch: float | None
    competitors: int | None
    potential_p10: int
    potential_p50: int
    potential_p90: int
    served: int  # customers already served in the zone (aggregated, k >= 10)
    gap: int  # potential customers not yet served
    annual_margin: int  # soles/year after provisions, funding and operating cost
    is_profitable: bool
    growth_score: float = Field(ge=0, le=1)
    inclusion_score: float = Field(ge=0, le=1)
    territory: str | None = None  # nearest Caja Trujillo branch, i.e. whose territory it is
    # (lng, lat) of a coastal cell clipped at the shore, to draw it without the sea; None
    # for inland cells, drawn as their plain hexagon.
    outline: list[tuple[float, float]] | None = None
    # Minutes to every branch, so distances follow the user's branch. Not sent to clients.
    minutes_by_branch: dict[str, float] | None = Field(None, exclude=True)
    # EXPERIMENT: also in the list, so the map can add them up by sector or district.
    population: int | None = None
    businesses: int | None = None


class ZoneExtras(BaseModel):
    """Fields only needed for a zone's card."""

    population: int | None
    businesses: int | None
    drivers: list[Driver]
    # District indicators (UNDP), for catalogue criteria.
    income_per_capita: float | None = None  # soles per person per month
    years_of_education: float | None = None


class Zone(ZoneRecord):
    """A zone as returned by the API, with values derived for the current request."""

    priority: float  # blend of growth and inclusion, see services/zones.py
    certainty: float  # 1 = narrow p10-p90 range, 0 = very wide
    economic_activity: int | None = None


class ZoneDetail(Zone, ZoneExtras):
    """Everything shown in a zone's card."""

    # Names from the catalogue the Caja configures (services/catalog.py), most relevant first.
    suggested_products: list[str]
    capture_actions: list[str]
    # Why each one applies: the catalogue criteria the zone meets, with its own figures.
    product_reasons: dict[str, str] = {}
    action_reasons: dict[str, str] = {}


class ZoneFilters(BaseModel):
    # Matches a zone's name or district, ignoring case and accents ("wichanzao", "porvenir").
    query: str | None = Field(None, min_length=1, max_length=80)
    # Branch the minutes are measured from (the user's); None = nearest branch.
    branch: str | None = Field(None, max_length=80)
    max_minutes: float | None = Field(None, gt=0, le=MAX_TRAVEL_MINUTES)
    only_profitable: bool = True
    inclusion_weight: float = Field(0, ge=0, le=1)
    limit: int | None = Field(None, gt=0)


class ZonesSummary(BaseModel):
    evaluated: int  # zones considered before filters
    profitable: int
    shown: int
    total_gap: int  # sum over shown zones
    # Non-profitable zones within the filters that the map does not draw (small or far away).
    hidden_unprofitable: int = 0


class UnprofitableZone(Zone):
    """A non-profitable zone the map still draws, so the user sees it was evaluated.

    saturated: the estimated already-served customers reach its potential (no gap).
    inclusion: a large gap close to a branch, but a negative margin (lower income means a
    higher expected loss): a candidate for inclusion programmes, not for regular capture.
    """

    reason: Literal["saturated", "inclusion"]


class ZonesResponse(BaseModel):
    source: DataSource
    synthetic: bool
    filters: ZoneFilters
    summary: ZonesSummary
    zones: list[Zone]
    # Only with only_profitable: drawn apart, never in the ranking or the totals.
    unprofitable: list[UnprofitableZone] = []


class RankingPageRequest(BaseModel):
    filters: ZoneFilters
    district: str | None = None
    no_competition: bool = False
    high_gap: bool = False
    reliable: bool = False
    allowed_h3: list[str] | None = None
    offset: int = Field(0, ge=0)
    page_size: int = Field(25, ge=1, le=100)


class RankingPage(BaseModel):
    zones: list[Zone]
    total: int


class ZoneDetailResponse(BaseModel):
    source: DataSource
    synthetic: bool
    zone: ZoneDetail


class BranchOut(BaseModel):
    name: str
    lat: float
    lng: float
    sede: str | None = None
    is_pilot: bool = False
    is_control: bool = False


class BranchesResponse(BaseModel):
    source: DataSource
    synthetic: bool
    branches: list[BranchOut]


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    version: str
    database: bool


class PlanItem(BaseModel):
    """One zone in the weekly capture plan."""

    h3: str
    name: str
    district: str
    gap: int
    visits: int  # advisor-visits assigned this week
    days: list[int]  # 1 = Monday … 5 = Friday
    assigned_to: str | None = None  # who the leader handed the zone to, if anyone


class CapturePlan(BaseModel):
    advisors: int
    days: int
    total_visits: int
    items: list[PlanItem]
    # Assumptions (editable in the app) and the filters the plan was built with, so the app
    # can rebuild it with other numbers.
    customers_per_visit: int = 50
    max_visits_per_zone: int = 3
    inclusion_weight: float = 0
    max_minutes: float | None = None
    branch: str | None = None


class PlanResponse(BaseModel):
    source: DataSource
    synthetic: bool
    plan: CapturePlan


class ToolCall(BaseModel):
    name: str
    arguments: dict


class HighlightAction(BaseModel):
    """Highlight cells on the map and dim the rest."""

    action: Literal["highlight"] = "highlight"
    h3: list[str]


class FocusAction(BaseModel):
    """Move the map to a point (e.g. the user's branch)."""

    action: Literal["focus"] = "focus"
    lat: float
    lng: float
    zoom: float = 13
    label: str = ""


class SelectZoneAction(BaseModel):
    """Open a zone's card."""

    action: Literal["select_zone"] = "select_zone"
    h3: str


# Map layer the user is looking at. Mirrored as `MapMetric` in the frontend.
MapLayer = Literal["priority", "gap", "margin", "economic_activity"]

# The sidebar's "near my branch" chip filters zones within this many minutes.
NEAR_BRANCH_MINUTES = 15


class SetViewAction(BaseModel):
    """Change what the sidebar shows: priority weight, map layer or the near-branch filter.

    Fields left as None keep the user's current setting.
    """

    action: Literal["set_view"] = "set_view"
    inclusion_weight: float | None = Field(None, ge=0, le=1)
    layer: MapLayer | None = None
    near_branch: bool | None = None


MapAction = Annotated[
    HighlightAction | FocusAction | SelectZoneAction | SetViewAction,
    Field(discriminator="action"),
]


class AssistantContext(BaseModel):
    """What the user is looking at, so the agent can default to it."""

    branch: str | None = None
    inclusion_weight: float = Field(0, ge=0, le=1)
    max_minutes: float | None = Field(None, gt=0, le=MAX_TRAVEL_MINUTES)
    layer: MapLayer | None = None
    selected_zone: str | None = None  # h3 of the zone card the user has open


class AssistantRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    context: AssistantContext = AssistantContext()


class AssistantResponse(BaseModel):
    mode: Literal["demo", "ai"]
    answer: str
    synthetic: bool = True
    tool_calls: list[ToolCall] = []
    actions: list[MapAction] = []
    plan: CapturePlan | None = None
    suggestions: list[str] = []  # follow-up questions shown as chips
    elapsed_ms: int = 0


# ── catalogue of products and capture actions ───────────────────────────────

CatalogKind = Literal["product", "action"]
# Zone figures a criterion can use (labels and units in services/catalog.py).
CriterionField = Literal[
    "businesses",
    "population",
    "gap",
    "potential",
    "annual_margin",
    "competitors",
    "minutes_to_branch",
    "inclusion",
    "growth",
    "certainty",
    "income",
    "education",
]


class Criterion(BaseModel):
    field: CriterionField
    op: Literal[">=", "<="]
    value: float


class CatalogItemIn(BaseModel):
    """A criterion of the catalogue: the zones it applies to (all criteria must hold) and what
    to do there. A product (`kind="product"`, `name` = the product) may carry its capture
    action; an action alone (`kind="action"`, `name` = the action) has no product."""

    kind: CatalogKind
    name: str = Field(min_length=2, max_length=120)
    action: str | None = Field(None, max_length=120)  # the product's capture action
    description: str = Field("", max_length=240)
    criteria: list[Criterion] = Field(default_factory=list, max_length=5)
    priority: int = Field(50, ge=1, le=100)  # higher first when several apply
    active: bool = True

    @model_validator(mode="after")
    def _clean_action(self) -> "CatalogItemIn":
        action = " ".join((self.action or "").split()) or None
        self.action = action if self.kind == "product" else None
        return self


class CatalogItem(CatalogItemIn):
    id: int


class CatalogField(BaseModel):
    """A zone figure available to criteria, as the catalogue screen shows it."""

    field: CriterionField
    label: str
    unit: str
    hint: str


class Coverage(BaseModel):
    """How many profitable zones an item reaches."""

    applies: int  # zones that meet every criterion
    shown: int  # zones where it makes the top 3 of its kind
    total: int  # profitable zones evaluated


class CatalogResponse(BaseModel):
    items: list[CatalogItem]
    fields: list[CatalogField]
    persistent: bool  # False: changes live in memory only (no database)
    read_only: bool = False  # public demo: the catalogue cannot be changed
    coverage: dict[int, Coverage] = {}


# ── sign-in ───────────────────────────────────────────────────────────────

Role = Literal["asesor", "lider", "jefe_zonal"]

ROLE_LABELS: dict[str, str] = {
    "asesor": "Asesor de negocios",
    "lider": "Líder administrador",
    "jefe_zonal": "Jefe zonal",
}


class UserOut(BaseModel):
    id: int
    username: str
    full_name: str
    role: Role
    role_label: str = ""
    branch: str | None = None
    sede: str | None = None


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=40)
    password: str = Field(min_length=1, max_length=200)


# ── synthetic pilot: portfolio, RCC prospects, activities, assignments, progress ─

AccountingStatus = Literal["vigente", "vencido", "judicial", "refinanciado", "cancelado"]
ActivityResult = Literal[
    "contactado", "no_contesta", "interesado", "solicitud", "desembolsado", "rechazado"
]
Channel = Literal["visita", "llamada", "whatsapp"]


class PortfolioFilters(BaseModel):
    """Filters that only apply to clients in the (synthetic) portfolio."""

    status: list[AccountingStatus] | None = None
    dpd_min: int | None = Field(None, ge=0)
    dpd_max: int | None = Field(None, ge=0)
    paid_min: int | None = Field(None, ge=0)
    paid_max: int | None = Field(None, ge=0)
    disbursed_from: date | None = None
    disbursed_to: date | None = None
    cancelled_from: date | None = None
    cancelled_to: date | None = None
    advisor_id: int | None = None
    product: list[str] | None = None
    q: str | None = Field(None, max_length=60)  # name, DNI or operation


class PortfolioRow(BaseModel):
    operation: str
    dni: str
    full_name: str
    phone: str
    account_number: str
    ledger_account: str
    product: str
    disbursed_amount: float
    balance: float
    balance_current: float
    balance_overdue: float
    balance_judicial: float
    balance_refinanced: float
    accounting_status: AccountingStatus
    installment_amount: float
    interest_rate: float
    disbursed_on: date
    term_installments: int
    installments_paid: int
    days_past_due: int
    cancelled_on: date | None
    advisor_id: int | None
    advisor_name: str | None
    branch: str
    sede: str
    h3: str | None
    lat: float
    lng: float


class PortfolioSummary(BaseModel):
    clients: int
    balance: float
    by_status: dict[str, int]
    overdue_ratio: float  # (vencido + judicial) / saldo


class PortfolioResponse(BaseModel):
    synthetic: bool = True
    summary: PortfolioSummary
    clients: list[PortfolioRow]


class RccDebtOut(BaseModel):
    entity: str
    credit_type: str
    balance: float
    rating: str
    days_past_due: int
    period: str


ActivityOrigin = Literal["cartera", "prospecto", "zona"]


class ActivityOut(BaseModel):
    id: int
    dni: str | None = None
    ruc: str | None = None  # a business of an assigned zone (then `dni` is empty)
    person_name: str | None = None  # the person's name, or the business's
    origin: ActivityOrigin = "cartera"  # own client, RCC prospect, or business of a zone
    advisor_id: int
    advisor_name: str | None = None
    at: datetime
    channel: str
    result: ActivityResult
    amount: float | None
    notes: str | None
    is_synthetic: bool


class ClientDetailResponse(BaseModel):
    synthetic: bool = True
    client: PortfolioRow
    zone_name: str | None
    rcc: list[RccDebtOut]
    activities: list[ActivityOut]


class ProspectOut(BaseModel):
    dni: str
    full_name: str
    phone: str
    h3: str | None
    zone_name: str | None
    lat: float
    lng: float
    lenders: int
    total_debt: float
    worst_rating: str
    last_result: str | None = None


class ZoneCount(BaseModel):
    h3: str
    zone_name: str | None
    count: int


class ProspectsResponse(BaseModel):
    synthetic: bool = True
    total: int
    prospects: list[ProspectOut]
    by_zone: list[ZoneCount]  # whole scope (not only this page), most prospects first


class ProspectDetailResponse(BaseModel):
    synthetic: bool = True
    prospect: ProspectOut
    rcc: list[RccDebtOut]
    activities: list[ActivityOut]


class ActivityIn(BaseModel):
    """About a person (`dni`) or a business of a zone assigned to the advisor (`ruc`)."""

    dni: str | None = Field(None, pattern=r"^\d{8}$")
    ruc: str | None = Field(None, pattern=r"^\d{11}$")
    channel: Channel
    result: ActivityResult
    amount: float | None = Field(None, gt=0, le=1_000_000)
    notes: str | None = Field(None, max_length=500)

    @model_validator(mode="after")
    def _person_or_business(self) -> "ActivityIn":
        if (self.dni is None) == (self.ruc is None):
            raise ValueError("Indica un DNI o un RUC (solo uno)")
        return self


class TeamMembershipIn(BaseModel):
    user_id: int
    starts_on: date
    ends_on: date


class TeamIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    memberships: list[TeamMembershipIn]


class TeamOut(BaseModel):
    id: int
    name: str
    branch: str
    members: list[UserOut]
    memberships: list[TeamMembershipIn] = []


class AssignmentIn(BaseModel):
    h3: str = Field(min_length=15, max_length=15)
    team_id: int | None = None
    advisor_id: int | None = None
    starts_on: date
    ends_on: date


class AssignmentOut(BaseModel):
    id: int
    h3: str
    zone_name: str | None
    branch: str
    team_id: int | None
    team_name: str | None
    advisor_id: int | None
    advisor_name: str | None
    assigned_at: datetime
    prospects: int = 0
    starts_on: date
    ends_on: date


class AssignmentsResponse(BaseModel):
    assignments: list[AssignmentOut]
    teams: list[TeamOut]
    advisors: list[UserOut] = []


class Progress(BaseModel):
    """Activity against monthly goals for one advisor, team or branch."""

    key: str
    label: str
    branch: str | None = None
    contacts: int
    effective: int  # contacts that reached the person
    applications: int
    disbursements: int
    disbursed_amount: float
    target_contacts: int
    target_disbursements: int
    target_amount: float
    pct: float  # 0-1, mean of the three targets (each capped at 100 %)
    portfolio_clients: int = 0
    portfolio_reached: int = 0  # own portfolio clients contacted this period


class DailyPoint(BaseModel):
    day: date
    contacts: int
    disbursements: int
    disbursed_amount: float


class ProgressResponse(BaseModel):
    synthetic: bool = True
    period: str
    total: Progress
    advisors: list[Progress]
    teams: list[Progress]
    branches: list[Progress]
    daily: list[DailyPoint]


# ── SUNAT businesses of a zone ──────────────────────────────────────────────
GeocodeLevel = Literal[
    "puerta_osm", "calle_urbanizacion", "calle", "urbanizacion", "google_calle", "sin_ubicar"
]


class BusinessLastActivity(BaseModel):
    """The latest activity an advisor recorded with the business, so no one repeats a visit."""

    advisor_name: str | None
    result: ActivityResult
    at: datetime
    count: int  # activities recorded with it so far


class BusinessOut(BaseModel):
    ruc: str
    name: str
    owner_name: str | None  # natural persons (RUC 10), or recorded in the field
    owner_source: Literal["sunat", "campo"] | None = None
    is_natural_person: bool
    address: str
    district: str | None
    geocode_level: GeocodeLevel
    lat: float | None
    lng: float | None
    last_activity: BusinessLastActivity | None = None


class FieldBusinessIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    ruc: str | None = Field(None, pattern=r"^(10|15|17|20)\d{9}$")  # None: informal
    owner_name: str | None = Field(None, max_length=120)
    activity: str | None = Field(None, max_length=80)
    notes: str | None = Field(None, max_length=500)
    lat: float | None = Field(None, ge=-9, le=-7)
    lng: float | None = Field(None, ge=-80, le=-78)


class FieldBusinessOut(BaseModel):
    id: int
    name: str
    ruc: str | None
    is_formal: bool
    owner_name: str | None
    activity: str | None
    notes: str | None
    advisor_name: str
    at: datetime
    lat: float | None
    lng: float | None


class BusinessesEstimate(BaseModel):
    """How the zone card's business estimate adds up (see modeling.cells.spread_by_location)."""

    estimate: int  # the zone card's figure
    located: int  # placed in the zone by door or street
    approximate: float  # share of those placed only at an urbanización centre, here or nearby
    unplaced: float  # share of the district's unplaced businesses, spread by buildings
    osm: int  # OpenStreetMap businesses counted on top


class BusinessesResponse(BaseModel):
    h3: str
    total: int
    by_level: dict[str, int]
    estimate: BusinessesEstimate | None = None
    businesses: list[BusinessOut]
    field: list[FieldBusinessOut] = []  # found by advisors in the field
    district: str | None = None
    unplaced_in_district: int = 0  # businesses of the district that could not be placed
    can_record: bool = False  # the viewer may record activities with these businesses


class UnplacedBusinessesResponse(BaseModel):
    """Businesses of a zone's district whose written address could not be placed."""

    district: str | None
    total: int
    businesses: list[BusinessOut]
