import { useEffect, useRef } from 'react'
import type { Branch, Zone } from '../../api'
import {
  DISTANCE_PRESETS,
  MAX_DISTANCE,
  MIN_DISTANCE,
  clampDistance,
  distanceLabel,
  type Distance,
  type ZoneFilterState,
} from '../../filters'
import type { MapMetric } from '../map/metrics'
import { METRICS } from '../map/metrics'
import { ClockIcon, CloseIcon, DownloadIcon, FileCsvIcon, FilePdfIcon, GroupIcon, LayersIcon, ListIcon, PinIcon, StoreIcon } from '../icons'
import { GROUPINGS, type Grouping } from '../map/groups'
import { useSession } from '../../session'
import { Combobox } from './Combobox'
import { GroupingSelector } from './GroupingSelector'
import { LayerSelector } from './LayerSelector'
import { Popover } from './Popover'
import { PriorityWeight } from './PriorityWeight'

type Props = {
  // data
  zones: Zone[]
  branches: Branch[]
  districts: string[]
  // filters
  filters: ZoneFilterState
  onFiltersChange: (filters: ZoneFilterState) => void
  branch: string | null
  onBranchChange: (branch: string | null) => void
  distance: Distance
  onDistanceChange: (distance: Distance) => void
  // view
  metric: MapMetric
  onMetricChange: (metric: MapMetric) => void
  inclusionWeight: number
  onInclusionWeightChange: (weight: number) => void
  grouping: Grouping
  onGroupingChange: (grouping: Grouping) => void
  showZoneNames: boolean
  onShowZoneNamesChange: (show: boolean) => void
  // exports
  onExportCsv: () => void
  onDownloadFichas: () => void
  fichas: number
  /** Non-profitable zones left off the map (small gap or far away); unknown with a district filter. */
  hiddenUnprofitable?: number
  /** Put the whole map back as it opened (filters, agency, layer and priority). */
  onClearAll: () => void
  /** Whether anything differs from how the map opened. */
  changed: boolean
  initialBranch: string | null
  initialDistance: Distance
  initialWeight: number
}

const ALL_BRANCHES = '' // the API then measures minutes from the nearest branch

/** Everything that narrows or changes the map, in one bar above it: search first. */
export function FilterBar(props: Props) {
  const role = useSession().user.role
  const canChooseTerritory = role === 'jefe_zonal'
  // EXPERIMENT: grouping is for those who plan territory (leader and zonal head), not advisors.
  const canGroup = role === 'lider' || role === 'jefe_zonal'
  const barRef = useRef<HTMLElement>(null)
  useEffect(() => {
    const bar = barRef.current
    const app = bar?.closest<HTMLElement>('.app')
    if (!bar || !app) return
    const observer = new ResizeObserver(() => {
      app.style.setProperty('--filterbar-height', `${bar.getBoundingClientRect().height}px`)
    })
    observer.observe(bar)
    return () => {
      observer.disconnect()
      app.style.removeProperty('--filterbar-height')
    }
  }, [])
  const { filters, onFiltersChange, branch, branches, distance } = props
  const branchNames = branches.map((b) => b.name)
  if (branch && !branchNames.includes(branch)) branchNames.unshift(branch) // before the list loads

  const layer = METRICS.find((m) => m.id === props.metric)
  const changes: { label: string; value: string; reset: string }[] = []
  if (filters.district) changes.push({ label: 'Distrito', value: filters.district, reset: 'Todos los distritos' })
  if (branch !== props.initialBranch) changes.push({
    label: 'Tienda', value: branch ?? 'Todas las tiendas', reset: props.initialBranch ?? 'Todas las tiendas',
  })
  if (distance !== props.initialDistance) changes.push({
    label: 'Tiempo de viaje', value: distanceLabel(distance), reset: distanceLabel(props.initialDistance),
  })
  if (props.metric !== 'priority') changes.push({
    label: 'Visualizar por', value: layer?.label ?? props.metric, reset: 'Prioridad',
  })
  if (props.inclusionWeight !== props.initialWeight) changes.push({
    label: 'Priorizar por', value: `${Math.round(props.inclusionWeight * 100)} % inclusión`,
    reset: `${Math.round(props.initialWeight * 100)} % inclusión`,
  })
  const group = GROUPINGS.find((g) => g.id === props.grouping)
  if (props.grouping !== 'none') changes.push({
    label: 'Agrupar por', value: group?.label ?? props.grouping, reset: 'Hexágonos',
  })
  if (props.grouping !== 'none' && !props.showZoneNames) changes.push({
    label: 'Nombres de zonas', value: 'Ocultos', reset: 'Visibles',
  })
  const clearDescription = changes.map((c) => `${c.label}: ${c.value} → ${c.reset}`).join('; ')

  return (
    <section ref={barRef} className="filterbar" aria-label="Filtros del mapa">
      <div className="fb-row">
        <span className="fb-title">Filtros:</span>
        {canChooseTerritory && <Combobox
          icon={<PinIcon size={16} />}
          label="Distrito"
          searchable
          value={filters.district ?? ''}
          onChange={(v) => onFiltersChange({ ...filters, district: v || null })}
          options={[
            { value: '', label: 'Todos los distritos' },
            ...props.districts.map((d) => ({ value: d, label: d })),
          ]}
        />}
        {canChooseTerritory && <Combobox
          icon={<StoreIcon size={16} />}
          label="Tienda"
          searchable
          value={branch ?? ALL_BRANCHES}
          onChange={(v) => props.onBranchChange(v || null)}
          options={[
            { value: ALL_BRANCHES, label: 'Todas las tiendas', hint: 'la más cercana' },
            ...branchNames.map((name) => ({
              value: name,
              label: name,
              hint: branches.find((b) => b.name === name)?.is_pilot ? 'tienda piloto' : undefined,
            })),
          ]}
        />}
        <Popover
          icon={<ClockIcon size={16} />}
          label={distanceLabel(distance)}
          width={320}
          title="Tiempo de viaje del asesor desde la tienda (máximo 2 h 30 min)"
        >
          <TravelTime value={distance} onChange={props.onDistanceChange} />
        </Popover>
        <span className="fb-sep" aria-hidden />
        <Popover
          icon={<LayersIcon size={16} />}
          label="Capa"
          width={340}
          title={`Visualizar por: ${layer?.label ?? ''} · y cómo se prioriza`}
        >
          <LayerSelector value={props.metric} onChange={props.onMetricChange} />
          <PriorityWeight value={props.inclusionWeight} onChange={props.onInclusionWeightChange} />
        </Popover>
        {canGroup && <Popover
          icon={<GroupIcon size={16} />}
          label={props.grouping === 'none' ? 'Agrupar' : `Agrupar: ${group?.label ?? ''}`}
          width={320}
          title="Agrupar los hexágonos por sector o distrito; al pasar el cursor, la suma de sus cifras"
        >
          <GroupingSelector value={props.grouping} onChange={props.onGroupingChange} />
        </Popover>}
        {canGroup && props.grouping !== 'none' && <Combobox
          icon={<ListIcon size={16} />}
          label="Nombres de zonas"
          heading="Nombres de zonas"
          value={props.showZoneNames ? 'show' : 'hide'}
          onChange={(value) => props.onShowZoneNamesChange(value === 'show')}
          options={[
            { value: 'show', label: 'Mostrar nombres' },
            { value: 'hide', label: 'Ocultar nombres' },
          ]}
        />}
        <button
          className="btn ghost tool clear-btn"
          onClick={props.onClearAll}
          disabled={!props.changed}
          aria-label={`Limpiar filtros${changes.length ? ` (${changes.length} cambios)` : ''}`}
          title={changes.length ? `Limpiar estos cambios: ${clearDescription}` : undefined}
        >
          <CloseIcon size={18} />
          {changes.length > 0 && <span className="count-badge">{changes.length}</span>}
        </button>

        <div className="fb-export">
          <Popover icon={<DownloadIcon size={16} />} label="Exportar" width={320} title="Descargar el ranking">
            {(close) => (
              <section className="pop-section">
                <span className="sec">Descargar</span>
                <div className="layer-list">
                  <button
                    className="layer-opt export-opt"
                    disabled={props.zones.length === 0}
                    onClick={() => {
                      props.onExportCsv()
                      close()
                    }}
                  >
                    <FileCsvIcon size={22} />
                    <span>
                      <b>Tabla en CSV</b>
                      <span>Las {props.zones.length} zonas del ranking con sus cifras, para abrir en Excel.</span>
                    </span>
                  </button>
                  <button
                    className="layer-opt export-opt"
                    disabled={props.fichas === 0}
                    onClick={() => {
                      props.onDownloadFichas()
                      close()
                    }}
                  >
                    <FilePdfIcon size={22} />
                    <span>
                      <b>Fichas en PDF</b>
                      <span>
                        Una ficha por zona, de las {props.fichas} primeras del ranking; se abre lista para guardar
                        como PDF.
                      </span>
                    </span>
                  </button>
                </div>
              </section>
            )}
          </Popover>
        </div>
      </div>
    </section>
  )
}

/** Travel-time filter: quick presets plus a slider and a number, 5 to 150 minutes. */
function TravelTime({ value, onChange }: { value: Distance; onChange: (d: Distance) => void }) {
  const minutes = value ?? MAX_DISTANCE
  return (
    <section className="pop-section travel">
      <span className="sec">Tiempo de viaje desde la tienda</span>
      <div className="chips">
        {DISTANCE_PRESETS.map((d) => (
          <button key={d} className={`chip ${value === d ? 'on' : ''}`} onClick={() => onChange(d)}>
            {distanceLabel(d).replace('Hasta ', '')}
          </button>
        ))}
        <button className={`chip ${value === null ? 'on' : ''}`} onClick={() => onChange(null)}>
          Cualquiera
        </button>
      </div>
      <div className="travel-edit">
        <input
          type="range"
          min={MIN_DISTANCE}
          max={MAX_DISTANCE}
          step={5}
          value={minutes}
          aria-label="Minutos de viaje"
          onChange={(e) => onChange(clampDistance(Number(e.target.value)))}
        />
        <label className="travel-num">
          <input
            type="number"
            min={MIN_DISTANCE}
            max={MAX_DISTANCE}
            step={5}
            value={value ?? ''}
            placeholder="—"
            aria-label="Minutos de viaje (número)"
            onChange={(e) => {
              const n = Number(e.target.value)
              if (e.target.value !== '' && Number.isFinite(n)) onChange(clampDistance(n))
            }}
          />
          min
        </label>
      </div>
      <span className="small note">
        Estimado por las calles (OpenStreetMap) a velocidad de tráfico diurno, sin tráfico en vivo. Máximo 2 h 30 min, el viaje más largo de un asesor.
      </span>
    </section>
  )
}
