// Mirrors backend/src/nawi/schemas.py. Keep both in sync.
export type DataSource = 'demo' | 'database'

export type DriverFeature =
  | 'population_density'
  | 'unbanked_businesses'
  | 'competitor_offices'
  | 'minutes_to_branch'
  | 'delinquency_rate'
  | 'built_up_growth'
  | 'income_per_capita'
  | 'years_of_education'
  | 'formal_businesses'

export type Driver = { feature: DriverFeature; contribution: number }

export type Zone = {
  h3: string
  name: string
  district: string
  lat: number
  lng: number
  minutes_to_branch: number | null
  competitors: number | null
  potential_p10: number
  potential_p50: number
  potential_p90: number
  served: number
  gap: number
  annual_margin: number
  is_profitable: boolean
  growth_score: number
  inclusion_score: number
  territory?: string | null
  /** (lng, lat) of a coastal zone clipped at the shore; absent for inland zones (plain hexagon). */
  outline?: [number, number][] | null
  priority: number
  certainty: number
  economic_activity: number | null
  // EXPERIMENT: summed by sector or district on the map
  population?: number | null
  businesses?: number | null
}

export type ZoneDetail = Zone & {
  population: number | null
  businesses: number | null
  drivers: Driver[]
  suggested_products: string[] // names from the Caja's catalogue
  capture_actions: string[]
  product_reasons: Record<string, string>
  action_reasons: Record<string, string>
}

export type ZoneFilters = {
  branch?: string | null
  inclusion_weight?: number
  max_minutes?: number | null
  only_profitable?: boolean
  limit?: number | null
}

export type ZonesSummary = {
  evaluated: number
  profitable: number
  shown: number
  total_gap: number
  /** Non-profitable zones within the filters that the map does not draw (small or far away). */
  hidden_unprofitable: number
}

/** A non-profitable zone the map still draws: no gap left, or a large gap but a negative margin. */
export type UnprofitableZone = Zone & { reason: 'saturated' | 'inclusion' }

export type ZonesResponse = {
  source: DataSource
  synthetic: boolean
  filters: Required<ZoneFilters>
  summary: ZonesSummary
  zones: Zone[]
  /** Drawn apart from the ranking; never counted in the totals. */
  unprofitable: UnprofitableZone[]
}

export type RankingPageQuery = {
  filters: ZoneFilters
  district: string | null
  reliable: boolean
  allowed_h3: string[] | null
}

export type RankingPage = { zones: Zone[]; total: number }

export type ZoneDetailResponse = { source: DataSource; synthetic: boolean; zone: ZoneDetail }

export type Branch = {
  name: string
  lat: number
  lng: number
  sede: string | null
  is_pilot: boolean
  is_control: boolean
}
export type BranchesResponse = { source: DataSource; synthetic: boolean; branches: Branch[] }

export type PlanItem = {
  h3: string
  name: string
  district: string
  gap: number
  visits: number
  days: number[]
  /** Who the leader handed the zone to, if anyone. */
  assigned_to?: string | null
}
export type CapturePlan = {
  advisors: number
  days: number
  total_visits: number
  items: PlanItem[]
  // Editable assumptions and the filters the plan was built with (to rebuild it).
  customers_per_visit: number
  max_visits_per_zone: number
  inclusion_weight: number
  max_minutes: number | null
  branch: string | null
}
export type PlanResponse = { source: DataSource; synthetic: boolean; plan: CapturePlan }

export type HighlightAction = { action: 'highlight'; h3: string[] }
export type FocusAction = { action: 'focus'; lat: number; lng: number; zoom: number; label: string }
export type SelectZoneAction = { action: 'select_zone'; h3: string }
/** Map layer, mirrors `MapLayer` in schemas.py (`MapMetric` in components/map/metrics.ts). */
export type MapLayer = 'priority' | 'gap' | 'margin' | 'economic_activity'
/** Filter bar changes requested by the assistant; null keeps the current setting. */
export type SetViewAction = {
  action: 'set_view'
  inclusion_weight: number | null
  layer: MapLayer | null
  near_branch: boolean | null
}
export type MapAction = HighlightAction | FocusAction | SelectZoneAction | SetViewAction

export type ToolCall = { name: string; arguments: Record<string, unknown> }

export type AssistantContext = {
  branch?: string | null
  inclusion_weight?: number
  max_minutes?: number | null
  layer?: MapLayer | null
  selected_zone?: string | null
}

export type AssistantResponse = {
  mode: 'demo' | 'ai'
  answer: string
  synthetic: boolean
  tool_calls: ToolCall[]
  actions: MapAction[]
  plan: CapturePlan | null
  suggestions: string[]
  elapsed_ms: number
}

// ── catalogue of products and capture actions (editable by the Caja) ──────────
export type CatalogKind = 'product' | 'action'
export type CriterionField =
  | 'businesses'
  | 'population'
  | 'gap'
  | 'potential'
  | 'annual_margin'
  | 'competitors'
  | 'minutes_to_branch'
  | 'inclusion'
  | 'growth'
  | 'certainty'
  | 'income'
  | 'education'
export type Criterion = { field: CriterionField; op: '>=' | '<='; value: number }
export type CatalogItemIn = {
  kind: CatalogKind
  name: string
  /** A product's capture action (one per product); always null for an action alone. */
  action?: string | null
  description: string
  criteria: Criterion[]
  priority: number
  active: boolean
}
export type CatalogItem = CatalogItemIn & { id: number }
export type CatalogField = { field: CriterionField; label: string; unit: string; hint: string }
export type Coverage = { applies: number; shown: number; total: number }
export type CatalogResponse = {
  items: CatalogItem[]
  fields: CatalogField[]
  persistent: boolean
  read_only: boolean // public demo: can be read, not changed
  coverage: Record<number, Coverage>
}

// ── sign-in and the synthetic pilot (mirrors schemas.py) ────────────────────

export type Role = 'asesor' | 'lider' | 'jefe_zonal'

export type User = {
  id: number
  username: string
  full_name: string
  role: Role
  role_label: string
  branch: string | null
  sede: string | null
}

export type AccountingStatus = 'vigente' | 'vencido' | 'judicial' | 'refinanciado' | 'cancelado'
export type ActivityResult = 'contactado' | 'no_contesta' | 'interesado' | 'solicitud' | 'desembolsado' | 'rechazado'
export type Channel = 'visita' | 'llamada' | 'whatsapp'

export type PortfolioFilters = {
  status?: AccountingStatus[]
  dpd_min?: number | null
  dpd_max?: number | null
  paid_min?: number | null
  paid_max?: number | null
  disbursed_from?: string | null
  disbursed_to?: string | null
  cancelled_from?: string | null
  cancelled_to?: string | null
  advisor_id?: number | null
  product?: string[]
  q?: string | null
}

export type PortfolioRow = {
  operation: string
  dni: string
  full_name: string
  phone: string
  account_number: string
  ledger_account: string
  product: string
  disbursed_amount: number
  balance: number
  balance_current: number
  balance_overdue: number
  balance_judicial: number
  balance_refinanced: number
  accounting_status: AccountingStatus
  installment_amount: number
  interest_rate: number
  disbursed_on: string
  term_installments: number
  installments_paid: number
  days_past_due: number
  cancelled_on: string | null
  advisor_id: number | null
  advisor_name: string | null
  branch: string
  sede: string
  h3: string | null
  lat: number
  lng: number
}

export type PortfolioResponse = {
  synthetic: boolean
  summary: { clients: number; balance: number; by_status: Record<string, number>; overdue_ratio: number }
  clients: PortfolioRow[]
}

export type RccDebt = {
  entity: string
  credit_type: string
  balance: number
  rating: string
  days_past_due: number
  period: string
}

/** Own client, RCC prospect, or business of a zone assigned to the advisor or their team. */
export type ActivityOrigin = 'cartera' | 'prospecto' | 'zona'

export type Activity = {
  id: number
  dni: string | null
  /** A business of an assigned zone (then `dni` is empty). */
  ruc: string | null
  /** The person's name, or the business's. */
  person_name: string | null
  origin: ActivityOrigin
  advisor_id: number
  advisor_name: string | null
  at: string
  channel: Channel
  result: ActivityResult
  amount: number | null
  notes: string | null
  is_synthetic: boolean
}

/** About a person (`dni`) or a business of an assigned zone (`ruc`): exactly one. */
export type ActivityIn = {
  dni?: string | null
  ruc?: string | null
  channel: Channel
  result: ActivityResult
  amount?: number | null
  notes?: string | null
}

export type ClientDetailResponse = {
  synthetic: boolean
  client: PortfolioRow
  zone_name: string | null
  rcc: RccDebt[]
  activities: Activity[]
}

export type Prospect = {
  dni: string
  full_name: string
  phone: string
  h3: string | null
  zone_name: string | null
  lat: number
  lng: number
  lenders: number
  total_debt: number
  worst_rating: string
  last_result: ActivityResult | null
}

export type ProspectsResponse = {
  synthetic: boolean
  total: number
  prospects: Prospect[]
  by_zone: { h3: string; zone_name: string | null; count: number }[]
}

export type ProspectDetailResponse = {
  synthetic: boolean
  prospect: Prospect
  rcc: RccDebt[]
  activities: Activity[]
}

export type TeamMembership = { user_id: number; starts_on: string; ends_on: string }
export type TeamInput = { name: string; memberships: TeamMembership[] }
export type Team = TeamInput & { id: number; branch: string; members: User[] }
export type AssignmentInput = { h3: string; team_id?: number | null; advisor_id?: number | null; starts_on: string; ends_on: string }

export type Assignment = {
  starts_on: string
  ends_on: string
  id: number
  h3: string
  zone_name: string | null
  branch: string
  team_id: number | null
  team_name: string | null
  advisor_id: number | null
  advisor_name: string | null
  assigned_at: string
  prospects: number
}

export type AssignmentsResponse = { assignments: Assignment[]; teams: Team[]; advisors: User[] }

export type Progress = {
  key: string
  label: string
  branch: string | null
  contacts: number
  effective: number
  applications: number
  disbursements: number
  disbursed_amount: number
  target_contacts: number
  target_disbursements: number
  target_amount: number
  pct: number
  portfolio_clients: number
  portfolio_reached: number
}

export type DailyPoint = { day: string; contacts: number; disbursements: number; disbursed_amount: number }

export type ProgressResponse = {
  synthetic: boolean
  period: string
  total: Progress
  advisors: Progress[]
  teams: Progress[]
  branches: Progress[]
  daily: DailyPoint[]
}

// ── SUNAT businesses of a zone ────────────────────────────────────────────
export type GeocodeLevel = 'puerta_osm' | 'calle_urbanizacion' | 'calle' | 'urbanizacion' | 'google_calle' | 'sin_ubicar'

export type Business = {
  ruc: string
  name: string
  owner_name: string | null
  owner_source: 'sunat' | 'campo' | null
  is_natural_person: boolean
  address: string
  district: string | null
  geocode_level: GeocodeLevel
  lat: number | null
  lng: number | null
  /** The latest activity recorded with it, so the team does not repeat a visit. */
  last_activity?: BusinessLastActivity | null
}

export type BusinessLastActivity = {
  advisor_name: string | null
  result: ActivityResult
  at: string
  count: number
}

/** How the zone card's business estimate adds up. */
export type BusinessesEstimate = {
  estimate: number
  /** Placed in the zone by door or street. */
  located: number
  /** Share of those placed only at an urbanización centre, here or in a neighbouring zone. */
  approximate: number
  /** Share of the district's unplaced businesses, spread by buildings. */
  unplaced: number
  /** OpenStreetMap businesses counted on top. */
  osm: number
}

export type BusinessesResponse = {
  h3: string
  total: number
  by_level: Partial<Record<GeocodeLevel, number>>
  estimate?: BusinessesEstimate | null
  businesses: Business[]
  field: FieldBusiness[]
  district: string | null
  /** Businesses of the district whose address could not be placed: they may be in this zone. */
  unplaced_in_district: number
  /** The viewer (an advisor of the zone or of its team) may record activities here. */
  can_record?: boolean
}

export type UnplacedBusinessesResponse = {
  district: string | null
  total: number
  businesses: Business[]
}

/** A business an advisor found in the field: informal (no RUC) or a formal one's owner. */
export type FieldBusiness = {
  id: number
  name: string
  ruc: string | null
  is_formal: boolean
  owner_name: string | null
  activity: string | null
  notes: string | null
  advisor_name: string
  at: string
  lat: number | null
  lng: number | null
}

export type FieldBusinessIn = {
  name: string
  ruc?: string | null
  owner_name?: string | null
  activity?: string | null
  notes?: string | null
  lat?: number | null
  lng?: number | null
}
