import type { Branch, Zone } from '../../api'
import { normalize } from '../../text'

/** One thing the map search can take the user to. */
export type SearchResult =
  | { kind: 'district'; key: string; label: string; detail: string; district: string }
  | { kind: 'zone'; key: string; label: string; detail: string; h3: string }
  | { kind: 'branch'; key: string; label: string; detail: string; branch: Branch }

export const SEARCH_GROUPS: { kind: SearchResult['kind']; title: string }[] = [
  { kind: 'district', title: 'Distritos' },
  { kind: 'zone', title: 'Zonas' },
  { kind: 'branch', title: 'Agencias' },
]

const LIMITS: Record<SearchResult['kind'], number> = { district: 3, zone: 5, branch: 3 }

/** Prefix matches first, then matches inside the name (accents and case ignored). */
function rank(text: string, needle: string): number | null {
  const at = normalize(text).indexOf(needle)
  if (at < 0) return null
  return at === 0 ? 0 : 1
}

function best<T>(items: T[], score: (item: T) => number | null, limit: number): T[] {
  return items
    .map((item, order) => ({ item, order, s: score(item) }))
    .filter((x): x is { item: T; order: number; s: number } => x.s !== null)
    .sort((a, b) => a.s - b.s || a.order - b.order) // ties keep the ranking order
    .slice(0, limit)
    .map((x) => x.item)
}

type Source = {
  zones: Zone[] // in ranking order
  unprofitable: Zone[]
  branches: Branch[]
  districts: string[]
}

/** Results grouped as districts, zones and agencies (the order of `SEARCH_GROUPS`). */
export function searchMap(query: string, { zones, unprofitable, branches, districts }: Source): SearchResult[] {
  const needle = normalize(query.trim())
  if (!needle) return []

  const districtResults = best(districts, (d) => rank(d, needle), LIMITS.district).map<SearchResult>((d) => ({
    kind: 'district',
    key: `d:${d}`,
    label: d,
    detail: 'Distrito',
    district: d,
  }))

  const rankedZones = best(
    [...zones, ...unprofitable],
    (z) => {
      const byName = rank(z.name, needle)
      if (byName !== null) return byName
      return rank(z.district, needle) === null ? null : 2
    },
    LIMITS.zone,
  )
  const profitable = new Set(zones.map((z) => z.h3))
  const zoneResults = rankedZones.map<SearchResult>((z) => ({
    kind: 'zone',
    key: `z:${z.h3}`,
    label: z.name,
    detail: `${z.district}${profitable.has(z.h3) ? '' : ' · fuera del ranking'}`,
    h3: z.h3,
  }))

  const branchResults = best(branches, (b) => rank(b.name, needle), LIMITS.branch).map<SearchResult>((b) => ({
    kind: 'branch',
    key: `b:${b.name}`,
    label: b.name,
    detail: b.is_pilot ? 'Agencia · tienda piloto' : 'Agencia',
    branch: b,
  }))

  return [...districtResults, ...zoneResults, ...branchResults]
}
