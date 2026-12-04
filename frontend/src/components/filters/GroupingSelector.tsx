import { GROUPINGS, type Grouping } from '../map/groups'

type Props = { value: Grouping; onChange: (grouping: Grouping) => void }

/** EXPERIMENT: outline the hexagons by sector or district, with their sums on hover. */
export function GroupingSelector({ value, onChange }: Props) {
  return (
    <section className="pop-section">
      <span className="sec">Agrupar por</span>
      <div className="layer-list" role="radiogroup" aria-label="Agrupar zonas por">
        {GROUPINGS.map((g) => (
          <button
            key={g.id}
            role="radio"
            aria-checked={value === g.id}
            className={`layer-opt ${value === g.id ? 'on' : ''}`}
            onClick={() => onChange(g.id)}
          >
            <b>{g.label}</b>
            <span>{g.hint}</span>
          </button>
        ))}
      </div>
    </section>
  )
}
