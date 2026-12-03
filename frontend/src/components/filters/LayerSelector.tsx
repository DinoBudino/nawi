import { METRICS, type MapMetric } from '../map/metrics'

type Props = { value: MapMetric; onChange: (metric: MapMetric) => void }

/** What the hexagons are coloured by; each option says what it means. */
export function LayerSelector({ value, onChange }: Props) {
  return (
    <section className="pop-section">
      <span className="sec">Qué colorea el mapa</span>
      <div className="layer-list" role="radiogroup" aria-label="Capa del mapa">
        {METRICS.map((m) => (
          <button
            key={m.id}
            role="radio"
            aria-checked={value === m.id}
            className={`layer-opt ${value === m.id ? 'on' : ''}`}
            onClick={() => onChange(m.id)}
          >
            <b>{m.label}</b>
            <span>{m.hint}</span>
          </button>
        ))}
      </div>
    </section>
  )
}
