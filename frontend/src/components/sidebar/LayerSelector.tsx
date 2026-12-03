import { METRICS, type MapMetric } from '../map/metrics'

type Props = { value: MapMetric; onChange: (metric: MapMetric) => void }

export function LayerSelector({ value, onChange }: Props) {
  return (
    <section className="group">
      <span className="sec">Capa del mapa</span>
      <div className="seg" role="radiogroup" aria-label="Capa del mapa">
        {METRICS.map((m) => (
          <button
            key={m.id}
            role="radio"
            aria-checked={value === m.id}
            className={value === m.id ? 'on' : ''}
            onClick={() => onChange(m.id)}
          >
            {m.label}
          </button>
        ))}
      </div>
      <span className="small">{METRICS.find((m) => m.id === value)?.hint}</span>
    </section>
  )
}
