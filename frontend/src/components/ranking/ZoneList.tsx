import type { Zone, ZonesSummary } from '../../api'
import { formatMargin, formatMinutes, formatNumber } from '../../format'

const PREVIEW = 5

type Props = {
  zones: Zone[]
  summary: ZonesSummary | null
  selected: string | null
  error: string
  onSelect: (h3: string) => void
  onOpenTable: () => void
}

/** Top of the ranking in the sidebar; the full, sortable table opens in a modal. */
export function ZoneList({ zones, summary, selected, error, onSelect, onOpenTable }: Props) {
  const visible = zones.slice(0, PREVIEW)
  const maxGap = Math.max(1, ...visible.map((z) => z.gap))

  return (
    <section className="group zones">
      <div className="between">
        <span className="sec">Ranking de zonas</span>
        {summary && (
          <span className="small" title={`${summary.profitable} zonas rentables de ${summary.evaluated} evaluadas`}>
            {zones.length} de {summary.profitable} rentables
          </span>
        )}
      </div>
      {error && <p className="error">{error}</p>}
      {!error && zones.length === 0 && summary && (
        <p className="small empty">Ninguna zona cumple los filtros. Prueba ampliar la distancia.</p>
      )}
      <ol className="list">
        {visible.map((z, i) => (
          <li key={z.h3}>
            <button className={`item ${z.h3 === selected ? 'sel' : ''}`} onClick={() => onSelect(z.h3)}>
              <span className="pos">{i + 1}</span>
              <span className="grow">
                <span className="zn">{z.name}</span>
                <span className="zd">
                  {z.district} · {formatMinutes(z.minutes_to_branch)}
                </span>
              </span>
              <span className="num">
                <b>
                  {formatNumber(z.gap)} <small>clientes</small>
                </b>
                <span>{formatMargin(z.annual_margin)}/año</span>
              </span>
              <span className="gapbar" aria-hidden>
                <i style={{ width: `${(z.gap / maxGap) * 100}%` }} />
              </span>
            </button>
          </li>
        ))}
      </ol>
      {zones.length > 0 && (
        <button className="btn ghost table-btn" onClick={onOpenTable}>
          Ver tabla completa · {zones.length} zonas
        </button>
      )}
    </section>
  )
}
