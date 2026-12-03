import type { ZonesSummary } from '../../api'
import { formatNumber } from '../../format'

export function MapSummary({ summary }: { summary: ZonesSummary }) {
  return (
    <div className="card map-summary">
      <span>
        <b>{summary.shown}</b> zonas rentables
      </span>
      <span className="dot" />
      <span>
        brecha total <b>~{formatNumber(summary.total_gap)}</b> clientes
      </span>
    </div>
  )
}
