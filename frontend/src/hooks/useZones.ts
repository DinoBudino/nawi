import { useEffect, useState } from 'react'
import { api, type ZoneFilters, type ZonesResponse } from '../api'

type Settled = { key: string; data: ZonesResponse | null; error: string }

const OFFLINE = 'No hay conexión con la API; reintentando cada pocos segundos. ¿Está corriendo `uv run nawi api`?'
const RETRY_MS = 3000

/**
 * Fetches /api/zones whenever the filters change, debounced because the slider fires
 * many changes. Keeps showing the previous result while the next one loads. If the API is
 * down (e.g. still starting or restarted), retries on its own until it answers.
 */
export function useZones(filters: ZoneFilters, debounceMs = 200) {
  const key = JSON.stringify(filters)
  const [settled, setSettled] = useState<Settled>({ key: '', data: null, error: '' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    let cancelled = false
    let retry: ReturnType<typeof setTimeout> | undefined
    const timer = setTimeout(() => {
      api
        .zones(JSON.parse(key) as ZoneFilters)
        .then((data) => !cancelled && setSettled({ key, data, error: '' }))
        .catch(() => {
          if (cancelled) return
          setSettled((s) => ({ ...s, key, error: OFFLINE }))
          retry = setTimeout(() => setAttempt((a) => a + 1), RETRY_MS)
        })
    }, debounceMs)
    return () => {
      cancelled = true
      clearTimeout(timer)
      clearTimeout(retry)
    }
  }, [key, debounceMs, attempt])

  return { data: settled.data, error: settled.error, loading: settled.key !== key }
}
