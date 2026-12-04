import type { Zone } from '../../api'

export type MapMetric = 'priority' | 'gap' | 'margin' | 'economic_activity'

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
    id: 'economic_activity',
    label: 'Actividad económica',
    legend: 'Actividad comercial · negocios estimados',
    hint: 'Dónde existe actividad comercial que podría generar demanda de financiamiento. Negocios según SUNAT y OpenStreetMap.',
  },
]

const raw: Record<MapMetric, (z: Zone) => number> = {
  priority: (z) => z.priority,
  gap: (z) => z.gap,
  margin: (z) => z.annual_margin,
  economic_activity: (z) => z.economic_activity ?? 0,
}

/** Value in 0..1 for colouring. Absolute metrics are scaled to the visible zones. Scores
 * (priority, certainty) are coloured by their rank among the visible zones: most zones sit in
 * a narrow band (certainty 0.6-0.7) with a few outliers, so a linear scale shows one colour. */
export function metricScale(metric: MapMetric, zones: Zone[]): (z: Zone) => number {
  if (metric === 'priority') {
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
