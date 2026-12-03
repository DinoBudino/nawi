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
  priority: number
  certainty: number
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

export type ZoneDetailResponse = { source: DataSource; synthetic: boolean; zone: ZoneDetail }

export type Branch = { name: string; lat: number; lng: number; is_pilot: boolean; is_control: boolean }
export type BranchesResponse = { source: DataSource; synthetic: boolean; branches: Branch[] }

export type PlanItem = { h3: string; name: string; district: string; gap: number; visits: number; days: number[] }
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
export type MapLayer = 'priority' | 'gap' | 'margin' | 'certainty'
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
