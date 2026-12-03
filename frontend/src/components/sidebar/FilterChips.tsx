import { DISTANCES, MIN_GAP, NO_FILTERS, activeFilters, type Distance, type ZoneFilterState } from '../../filters'

/** The assistant's "near my branch" means this distance. */
export const NEAR_BRANCH_MINUTES = 15

type Props = {
  distance: Distance
  onDistanceChange: (distance: Distance) => void
  filters: ZoneFilterState
  onFiltersChange: (filters: ZoneFilterState) => void
  districts: string[]
  /** Non-profitable zones left off the map (small gap or far away); unknown with a district filter. */
  hiddenUnprofitable?: number
}

const TOGGLES: { key: 'noCompetition' | 'highGap' | 'reliable'; label: string; title: string }[] = [
  { key: 'noCompetition', label: 'Sin competencia', title: 'Sin bancos ni cajeros de otras entidades a 1 km' },
  { key: 'highGap', label: `Brecha ≥ ${MIN_GAP}`, title: `Al menos ${MIN_GAP} clientes potenciales no atendidos` },
  {
    key: 'reliable',
    label: 'Certeza alta',
    title: 'Rango p10–p90 estrecho: las cifras de potencial son más firmes (no implica más prioridad)',
  },
]

export function FilterChips({
  distance,
  onDistanceChange,
  filters,
  onFiltersChange,
  districts,
  hiddenUnprofitable,
}: Props) {
  const count = activeFilters(filters) + Number(distance !== null)
  const clear = () => {
    onFiltersChange(NO_FILTERS)
    onDistanceChange(null)
  }
  return (
    <section className="group filters">
      <div className="between">
        <span className="sec">Filtros{count > 0 && ` · ${count}`}</span>
        {count > 0 && (
          <button className="text-btn" onClick={clear}>
            Limpiar
          </button>
        )}
      </div>

      <div className="field">
        <span className="label">Distancia a mi agencia</span>
        <div className="seg sm" role="radiogroup" aria-label="Distancia a mi agencia">
          {DISTANCES.map((d) => (
            <button
              key={String(d)}
              role="radio"
              aria-checked={distance === d}
              className={distance === d ? 'on' : ''}
              onClick={() => onDistanceChange(d)}
            >
              {d === null ? 'Todas' : `${d} min`}
            </button>
          ))}
        </div>
      </div>

      <label className="field">
        <span className="label">Distrito</span>
        <select
          className="select"
          value={filters.district ?? ''}
          onChange={(e) => onFiltersChange({ ...filters, district: e.target.value || null })}
        >
          <option value="">Todos los distritos</option>
          {districts.map((d) => (
            <option key={d} value={d}>
              {d}
            </option>
          ))}
        </select>
      </label>

      <div className="chips">
        {TOGGLES.map((t) => (
          <button
            key={t.key}
            className={`chip ${filters[t.key] ? 'on' : 'outline'}`}
            aria-pressed={filters[t.key]}
            title={t.title}
            onClick={() => onFiltersChange({ ...filters, [t.key]: !filters[t.key] })}
          >
            {filters[t.key] ? '✓ ' : ''}
            {t.label}
          </button>
        ))}
      </div>
      <span className="small note">
        Se colorean las zonas con margen esperado positivo. En gris, mercados saturados; con borde
        punteado, mucha brecha pero margen negativo (candidatas para inclusión). Ninguna entra al ranking.
        {hiddenUnprofitable ? ` ${hiddenUnprofitable} zonas no rentables pequeñas o lejanas no se muestran.` : ''}
      </span>
    </section>
  )
}
