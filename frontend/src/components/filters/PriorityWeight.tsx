type Props = { value: number; onChange: (weight: number) => void }

/** Growth ↔ financial-inclusion trade-off. `value` is the inclusion weight, 0..1. */
export function PriorityWeight({ value, onChange }: Props) {
  const percent = Math.round(value * 100)
  return (
    <section className="pop-section">
      <div className="between">
        <span className="sec">Priorizar por</span>
        <span className="mono accent">{percent} % inclusión</span>
      </div>
      <input
        className="slider"
        type="range"
        min={0}
        max={100}
        step={5}
        value={percent}
        onChange={(e) => onChange(Number(e.target.value) / 100)}
        style={{ '--fill': `${percent}%` } as React.CSSProperties}
        aria-label="Peso de la inclusión financiera frente al crecimiento"
      />
      <div className="between small">
        <span>Crecimiento</span>
        <span>Inclusión</span>
      </div>
      <span className="small note">
        Crecimiento favorece las zonas con más margen esperado; inclusión, las de poco crédito, lejos de puntos
        financieros y con menor ingreso. Ordena el ranking y colorea el mapa en la capa Prioridad.
      </span>
    </section>
  )
}
