import type { Zone, ZonesSummary } from './api'

/** Travel time to the user's branch, in minutes (null = whole city). Estimated over the OSM
 * road network at daytime speeds. Editable up to the longest trip an advisor makes (2 h 30 min). */
export type Distance = number | null
export const DISTANCE_PRESETS = [15, 30, 60, 90, 120, 150] as const
export const MIN_DISTANCE = 5
export const MAX_DISTANCE = 150
export const DEFAULT_DISTANCE: Distance = 15

/** "Hasta 45 min", "Hasta 2 h 30 min" or "Cualquier distancia". */
export function distanceLabel(d: Distance): string {
  if (d === null) return 'Cualquier distancia'
  const h = Math.floor(d / 60)
  const m = d % 60
  return `Hasta ${h ? `${h} h${m ? ` ${m} min` : ''}` : `${m} min`}`
}

export function clampDistance(minutes: number): number {
  return Math.min(MAX_DISTANCE, Math.max(MIN_DISTANCE, Math.round(minutes / 5) * 5))
}
/** The assistant's "near my branch" means this distance. */
export const NEAR_BRANCH_MINUTES = 15

export const MIN_GAP = 500 // "brecha alta": customers not served yet
export const RELIABLE_CERTAINTY = 0.65 // p10-p90 range under ~35 % of the estimate

/** Filters applied in the browser on top of the API's (distance and positive margin). */
export type ZoneFilterState = {
  district: string | null
  noCompetition: boolean
  highGap: boolean
  reliable: boolean
}

export const NO_FILTERS: ZoneFilterState = {
  district: null,
  noCompetition: false,
  highGap: false,
  reliable: false,
}

export function activeFilters(f: ZoneFilterState): number {
  return Number(f.district !== null) + Number(f.noCompetition) + Number(f.highGap) + Number(f.reliable)
}

export function applyFilters(zones: Zone[], f: ZoneFilterState): Zone[] {
  return zones.filter(
    (z) =>
      (f.district === null || z.district === f.district) &&
      (!f.noCompetition || (z.competitors ?? 0) === 0) &&
      (!f.highGap || z.gap >= MIN_GAP) &&
      (!f.reliable || z.certainty >= RELIABLE_CERTAINTY),
  )
}

/** The API summary recomputed for the zones left after the browser filters. */
export function filteredSummary(summary: ZonesSummary, zones: Zone[]): ZonesSummary {
  return { ...summary, shown: zones.length, total_gap: zones.reduce((sum, z) => sum + z.gap, 0) }
}

export function certaintyLabel(certainty: number): 'Alta' | 'Media' | 'Baja' {
  if (certainty >= RELIABLE_CERTAINTY) return 'Alta'
  return certainty >= 0.45 ? 'Media' : 'Baja'
}
