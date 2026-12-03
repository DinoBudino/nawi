import type { Zone } from '../../api'

/** The zone to compare `zone` with: the top of the ranking, or the second if it is the top. */
export function compareTarget(zone: Zone, ranking: Zone[]): Zone | null {
  return ranking.find((z) => z.h3 !== zone.h3) ?? null
}
