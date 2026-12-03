"""Pydantic models shared by the API, the repositories, the services and the agent.

Mirrored in `frontend/src/api/types.ts`: keep both in sync.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, Field

DataSource = Literal["demo", "database"]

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
    # Minutes to every branch, so distances follow the user's branch. Not sent to clients.
    minutes_by_branch: dict[str, float] | None = Field(None, exclude=True)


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
    max_minutes: float | None = Field(None, gt=0)
    only_profitable: bool = True
    inclusion_weight: float = Field(0.4, ge=0, le=1)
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


class ZoneDetailResponse(BaseModel):
    source: DataSource
    synthetic: bool
    zone: ZoneDetail


class BranchOut(BaseModel):
    name: str
    lat: float
    lng: float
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


class CapturePlan(BaseModel):
    advisors: int
    days: int
    total_visits: int
    items: list[PlanItem]
    # Assumptions (editable in the app) and the filters the plan was built with, so the app
    # can rebuild it with other numbers.
    customers_per_visit: int = 50
    max_visits_per_zone: int = 3
    inclusion_weight: float = 0.4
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
MapLayer = Literal["priority", "gap", "margin", "certainty"]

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
    inclusion_weight: float = Field(0.4, ge=0, le=1)
    max_minutes: float | None = Field(None, gt=0)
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
    """A product or capture action and the zones it applies to (all criteria must hold)."""

    kind: CatalogKind
    name: str = Field(min_length=2, max_length=80)
    description: str = Field("", max_length=240)
    criteria: list[Criterion] = Field(default_factory=list, max_length=5)
    priority: int = Field(50, ge=1, le=100)  # higher first when several apply
    active: bool = True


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
