import type { ZoneDetail } from '../../api'
import { formatMargin, formatMinutes, formatNumber } from '../../format'
import { RangeBar } from './RangeBar'

type Props = {
  zone: ZoneDetail
  compareWith: string | null // the zone "Comparar" asks the assistant about
  onCompare: () => void
  onClose: () => void
  onOpenDetail: () => void
  pending?: boolean
  action?: { label: string; run: () => void } | null
}

export function ZoneCard({ zone, compareWith, onCompare, onClose, onOpenDetail, pending = false, action }: Props) {
  return (
    <div className="card pop" role="dialog" aria-label={`Ficha de ${zone.name}`} aria-busy={pending || undefined}>
      <div className="between top">
        <div>
          <h3>{zone.name}</h3>
          <div className="small">
            {zone.district} · {formatMinutes(zone.minutes_to_branch)}
          </div>
          {pending && <div className="zone-loading-hint" role="status">Cargando siguiente zona…</div>}
        </div>
        <button className="close" onClick={onClose} aria-label="Cerrar ficha">
          ✕
        </button>
      </div>
      <div className="hr" />
      <div className="kv">
        <span>Potencial estimado</span>
        <b>~{formatNumber(zone.potential_p50)} clientes</b>
      </div>
      <div className="kv">
        <span title="Indicador agregado del sistema financiero (SBS); no identifica clientes ni reemplaza el RCC.">
          Ya atendidos
        </span>
        <b>{formatNumber(zone.served)}</b>
      </div>
      <div className="kv">
        <span>Brecha</span>
        <b>~{formatNumber(zone.gap)} clientes</b>
      </div>
      <div className="kv">
        <span>Margen ajustado por riesgo</span>
        <b>{formatMargin(zone.annual_margin)} / año</b>
      </div>
      <div className="kv">
        <span title="Potencial alcanzable según 40 modelos reentrenados: percentiles 10 y 90">
          Rango del potencial (p10–p90)
        </span>
        <b>
          {formatNumber(zone.potential_p10)}–{formatNumber(zone.potential_p90)}
        </b>
      </div>
      <RangeBar p10={zone.potential_p10} p50={zone.potential_p50} p90={zone.potential_p90} />
      {zone.suggested_products[0] && (
        <div className="kv center">
          <span>
            Producto sugerido <em className="tag">criterios</em>
          </span>
          <span className="chip on sm">{zone.suggested_products[0]}</span>
        </div>
      )}
      {zone.suggested_products[0] && zone.product_reasons[zone.suggested_products[0]] && (
        <span className="why right">Por criterios: {zone.product_reasons[zone.suggested_products[0]]}</span>
      )}
      <div className="row">
        <button className="btn primary grow" onClick={onOpenDetail} disabled={pending}>
          Ver ficha completa
        </button>
        <button
          className="btn ghost"
          onClick={onCompare}
          disabled={pending || !compareWith}
          title={compareWith ? `Pide al asistente comparar con ${compareWith}` : undefined}
        >
          Comparar
        </button>
      </div>
      {action && (
        <button className="btn ghost assign-btn" onClick={action.run} disabled={pending}>
          {action.label}
        </button>
      )}
    </div>
  )
}
