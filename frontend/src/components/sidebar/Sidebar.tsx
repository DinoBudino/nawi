import { useState } from 'react'
import type { Zone, ZonesSummary } from '../../api'
import { MAX_FICHAS } from '../../fichas'
import type { Distance, ZoneFilterState } from '../../filters'
import { downloadText, zonesToCsv } from '../../format'
import type { MapMetric } from '../map/metrics'
import { FilterChips } from './FilterChips'
import { LayerSelector } from './LayerSelector'
import { PriorityWeight } from './PriorityWeight'
import { ZoneList } from './ZoneList'
import { ZonesTable } from './ZonesTable'

type Props = {
  metric: MapMetric
  onMetricChange: (metric: MapMetric) => void
  inclusionWeight: number
  onInclusionWeightChange: (weight: number) => void
  distance: Distance
  onDistanceChange: (distance: Distance) => void
  filters: ZoneFilterState
  onFiltersChange: (filters: ZoneFilterState) => void
  districts: string[]
  zones: Zone[]
  summary: ZonesSummary | null
  synthetic: boolean
  selected: string | null
  onSelect: (h3: string) => void
  onDownloadFichas: () => void
  error: string
}

export function Sidebar(props: Props) {
  const [tableOpen, setTableOpen] = useState(false)
  const exportCsv = () =>
    downloadText('nawi-zonas-priorizadas.csv', zonesToCsv(props.zones, props.synthetic))
  const fichas = Math.min(MAX_FICHAS, props.zones.length)

  return (
    <aside className="sidebar">
      <div className="sidebar-scroll">
        <div className="panel-card">
          <LayerSelector value={props.metric} onChange={props.onMetricChange} />
          <div className="hr" />
          <PriorityWeight value={props.inclusionWeight} onChange={props.onInclusionWeightChange} />
        </div>
        <div className="panel-card">
          <FilterChips
            distance={props.distance}
            onDistanceChange={props.onDistanceChange}
            filters={props.filters}
            onFiltersChange={props.onFiltersChange}
            districts={props.districts}
            hiddenUnprofitable={props.filters.district ? undefined : props.summary?.hidden_unprofitable}
          />
        </div>
        <div className="panel-card">
          <ZoneList
            zones={props.zones}
            summary={props.summary}
            selected={props.selected}
            error={props.error}
            onSelect={props.onSelect}
            onOpenTable={() => setTableOpen(true)}
          />
        </div>
      </div>
      <div className="actions sidebar-foot">
        <button className="btn ghost" onClick={exportCsv} disabled={props.zones.length === 0}>
          Exportar CSV
        </button>
        <button
          className="btn ghost"
          onClick={props.onDownloadFichas}
          disabled={fichas === 0}
          title={`Fichas de las ${fichas} primeras zonas del ranking, listas para guardar en PDF`}
        >
          Fichas PDF · top {fichas}
        </button>
      </div>
      {tableOpen && (
        <ZonesTable
          zones={props.zones}
          selected={props.selected}
          onSelect={(h3) => {
            props.onSelect(h3)
            setTableOpen(false)
          }}
          onClose={() => setTableOpen(false)}
          onExport={exportCsv}
        />
      )}
    </aside>
  )
}
