import { useEffect, useState } from 'react'
import { api, type ZoneDetail } from '../api'

type Settled = { key: string; zone: ZoneDetail | null; error: string }

/** Loads one zone's card. Returns null while nothing is selected. */
export function useZoneDetail(
  h3: string | null,
  inclusionWeight: number,
  branch: string | null = null,
  version = 0, // bump to reload (e.g. after the catalogue changes)
) {
  const key = h3 ? `${h3}:${inclusionWeight}:${branch ?? ''}:${version}` : ''
  const [settled, setSettled] = useState<Settled>({ key: '', zone: null, error: '' })

  useEffect(() => {
    if (!h3) return
    let cancelled = false
    api
      .zone(h3, inclusionWeight, branch)
      .then((r) => !cancelled && setSettled({ key, zone: r.zone, error: '' }))
      .catch(() => !cancelled && setSettled({ key, zone: null, error: 'No se pudo cargar la ficha.' }))
    return () => {
      cancelled = true
    }
  }, [h3, inclusionWeight, branch, key])

  if (!h3) return { zone: null, previousZone: null, error: '', loading: false }
  const fresh = settled.key === key
  // While the next zone loads, keep the previous card only if it is the same zone.
  const zone = fresh || settled.zone?.h3 === h3 ? settled.zone : null
  return { zone, previousZone: !fresh && !zone ? settled.zone : null, error: fresh ? settled.error : '', loading: !fresh }
}
