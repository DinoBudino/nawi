import { useEffect, useRef } from 'react'
import type { Branch, Zone } from '../../api'
import {
  DEFAULT_DISTANCE,
  DISTANCE_PRESETS,
  MAX_DISTANCE,
  MIN_DISTANCE,
  MIN_GAP,
  clampDistance,
  distanceLabel,
  NO_FILTERS,
  activeFilters,
  type Distance,
  type ZoneFilterState,
} from '../../filters'
import type { MapMetric } from '../map/metrics'
import { METRICS } from '../map/metrics'
import { ClockIcon, DownloadIcon, EraserIcon, FileCsvIcon, FilePdfIcon, FilterIcon, LayersIcon, PinIcon, ResetIcon, StoreIcon } from '../icons'
import { Combobox } from './Combobox'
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
}

const TOGGLES: { key: 'noCompetition' | 'highGap' | 'reliable'; label: string; help: string }[] = [
  {
    key: 'noCompetition',
    label: 'Sin competencia cerca',
    help: 'Zonas sin bancos ni cajeros de otras entidades a 1 km a la redonda.',
  },
  {
    key: 'highGap',
    label: `Mucha brecha (≥ ${MIN_GAP})`,
    help: `Zonas con al menos ${MIN_GAP} clientes potenciales que hoy nadie atiende (la «brecha»).`,
  },
  {
    key: 'reliable',
    label: 'Estimación confiable',
    help: 'Zonas donde el rango de la estimación (p10–p90) es estrecho, así que las cifras son más firmes. No implica más prioridad.',
  },
]

const ALL_BRANCHES = '' // the API then measures minutes from the nearest branch

/** Everything that narrows or changes the map, in one bar above it: search first. */
export function FilterBar(props: Props) {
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
  // What differs from the starting view (the agency's default distance does not count).
  const count = activeFilters(filters) + Number(distance !== DEFAULT_DISTANCE)
  const reset = () => {
    onFiltersChange(NO_FILTERS)
    props.onDistanceChange(DEFAULT_DISTANCE)
  }
  const branchNames = branches.map((b) => b.name)
  if (branch && !branchNames.includes(branch)) branchNames.unshift(branch) // before the list loads

  const layer = METRICS.find((m) => m.id === props.metric)

  return (
    <section ref={barRef} className="filterbar" aria-label="Filtros del mapa">
      <div className="fb-row">
        <span className="fb-title">Filtros:</span>
        <Combobox
          icon={<PinIcon size={16} />}
          label="Distrito"
          searchable
          value={filters.district ?? ''}
          onChange={(v) => onFiltersChange({ ...filters, district: v || null })}
          options={[
            { value: '', label: 'Todos los distritos' },
            ...props.districts.map((d) => ({ value: d, label: d })),
          ]}
        />
        <Combobox
          icon={<StoreIcon size={16} />}
          label="Agencia"
          searchable
          value={branch ?? ALL_BRANCHES}
          onChange={(v) => props.onBranchChange(v || null)}
          options={[
            { value: ALL_BRANCHES, label: 'Todas las agencias', hint: 'la más cercana' },
            ...branchNames.map((name) => ({
              value: name,
              label: name,
              hint: branches.find((b) => b.name === name)?.is_pilot ? 'tienda piloto' : undefined,
            })),
          ]}
        />
        <Popover
          icon={<ClockIcon size={16} />}
          label={distanceLabel(distance)}
          width={320}
          title="Tiempo de viaje del asesor desde la agencia (máximo 2 h 30 min)"
        >
          <TravelTime value={distance} onChange={props.onDistanceChange} />
        </Popover>
        <span className="fb-sep" aria-hidden />
        <Popover
          icon={<FilterIcon size={16} />}
          label="Criterios"
          badge={count}
          width={360}
          title="Mostrar solo las zonas que cumplan estos criterios"
        >
          <section className="pop-section">
            <span className="sec">Mostrar solo zonas con…</span>
            <ul className="toggle-list">
              {TOGGLES.map((t) => (
                <li key={t.key}>
                  <button
                    className="toggle-row"
                    role="switch"
                    aria-checked={filters[t.key]}
                    onClick={() => onFiltersChange({ ...filters, [t.key]: !filters[t.key] })}
                  >
                    <span className={`toggle ${filters[t.key] ? 'on' : ''}`}>
                      <i />
                    </span>
                    <span>
                      <b>{t.label}</b>
                      <span>{t.help}</span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
          <span className="small note">
            Se colorean las zonas con margen esperado positivo. En gris, mercados saturados; con borde punteado, mucha
            brecha pero margen negativo (candidatas para inclusión). Ninguna entra al ranking.
            {props.hiddenUnprofitable
              ? ` ${props.hiddenUnprofitable} zonas no rentables pequeñas o lejanas no se muestran.`
              : ''}
          </span>
          {count > 0 && (
            <button className="btn ghost tool reset-btn" onClick={reset}>
              <ResetIcon size={14} /> Restablecer filtros · {count}
            </button>
          )}
        </Popover>
        <Popover
          icon={<LayersIcon size={16} />}
          label="Capa"
          width={340}
          title={`Visualizar por: ${layer?.label ?? ''} · y cómo se prioriza`}
        >
          <LayerSelector value={props.metric} onChange={props.onMetricChange} />
          <PriorityWeight value={props.inclusionWeight} onChange={props.onInclusionWeightChange} />
        </Popover>
        <button
          className="btn ghost tool clear-btn"
          onClick={props.onClearAll}
          disabled={!props.changed}
          title="Quitar los filtros y volver a la vista inicial del mapa"
        >
          <EraserIcon size={16} /> Limpiar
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
      <span className="sec">Tiempo de viaje desde la agencia</span>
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
