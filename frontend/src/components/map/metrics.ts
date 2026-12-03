import type { Zone } from '../../api'

export type MapMetric = 'priority' | 'gap' | 'margin' | 'certainty'

export const METRICS: { id: MapMetric; label: string; legend: string; hint: string }[] = [
  {
    id: 'priority',
    label: 'Prioridad',
    legend: 'Prioridad de captación',
    hint: 'Mezcla de crecimiento e inclusión según «Priorizar por».',
  },
  { id: 'gap', label: 'Brecha', legend: 'Clientes potenciales no atendidos', hint: 'Clientes que la zona podría tener y hoy no atiende nadie.' },
  { id: 'margin', label: 'Margen', legend: 'Margen anual esperado', hint: 'Soles al año tras fondeo, gastos y pérdida esperada.' },
  {
    id: 'certainty',
    label: 'Certeza',
    legend: 'Certeza de la estimación (rango p10–p90)',
    hint: 'Qué tan estrecho es el rango del potencial: oscuro = más seguro.',
  },
]

const raw: Record<MapMetric, (z: Zone) => number> = {
  priority: (z) => z.priority,
  gap: (z) => z.gap,
  margin: (z) => z.annual_margin,
  certainty: (z) => z.certainty,
}

/** Value in 0..1 for colouring. Absolute metrics are scaled to the visible zones. Scores
 * (priority, certainty) are coloured by their rank among the visible zones: most zones sit in
 * a narrow band (certainty 0.6-0.7) with a few outliers, so a linear scale shows one colour. */
export function metricScale(metric: MapMetric, zones: Zone[]): (z: Zone) => number {
  if (metric === 'priority' || metric === 'certainty') {
    const sorted = zones.map(raw[metric]).sort((a, b) => a - b)
    const last = Math.max(1, sorted.length - 1)
    return (z) => {
      const v = raw[metric](z)
      let below = 0
      while (below < sorted.length && sorted[below] < v) below++
      return below / last
    }
  }
  const max = Math.max(1, ...zones.map(raw[metric]))
  return (z) => Math.max(0, raw[metric](z)) / max
}
