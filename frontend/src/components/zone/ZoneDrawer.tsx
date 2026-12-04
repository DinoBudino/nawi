import { useEffect, useState } from 'react'
import { api, DRIVER_LABELS, type BusinessesResponse, type Zone, type ZoneDetail } from '../../api'
import { certaintyLabel } from '../../filters'
import { formatMargin, formatMinutes, formatNumber } from '../../format'
import { BusinessesModal } from '../../views/BusinessesModal'

type Props = {
  zone: ZoneDetail
  rank: number | null // position in the current ranking (null if filtered out)
  peers: Zone[] // the current ranking, to put the zone's figures in context
  synthetic: boolean
  compareWith: string | null
  compareRank: number
  onCompare: () => void
  onDownload: () => void
  onBack: () => void
  onOpenCatalog?: () => void
  pending?: boolean
}

const n = (value: number | null) => (value === null ? 's/d' : formatNumber(value))

/** Share of the other zones in the ranking below this value (0–100). */
function percentile(value: number, values: number[]): number | null {
  if (values.length < 5) return null
  return Math.round((values.filter((v) => v < value).length / values.length) * 100)
}

/** "más que el 80 % de las zonas", or "la mayor del ranking" at the top. */
function compared(pct: number | null): string {
  if (pct === null) return ''
  return pct >= 100 ? 'la mayor del ranking' : `más que el ${pct} % de las zonas`
}

/** Mid-sentence label: lower-case first letter only ("negocios formales"). */
const inSentence = (label: string) => label.charAt(0).toLowerCase() + label.slice(1)

function thousands(soles: number): string {
  return `S/ ${formatNumber(Math.round(soles / 1000))} mil`
}

/** "catálogo" tag; a link to the catalogue for the roles that can open it. */
function CatalogTag({ onOpen }: { onOpen?: () => void }) {
  if (!onOpen) return <em className="tag">catálogo</em>
  return (
    <button type="button" className="tag link-tag" onClick={onOpen} title="Ver o editar los criterios en el catálogo">
      catálogo
    </button>
  )
}

export function ZoneDrawer(props: Props) {
  const { zone, rank, peers, synthetic, compareWith, compareRank, onCompare, onDownload, onBack, onOpenCatalog, pending = false } = props
  const drivers = [...zone.drivers].sort((a, b) => Math.abs(b.contribution) - Math.abs(a.contribution))
  const total = drivers.reduce((sum, d) => sum + Math.abs(d.contribution), 0) || 1
  const maxContribution = Math.max(0.01, ...drivers.map((d) => Math.abs(d.contribution)))
  const certainty = certaintyLabel(zone.certainty)
  const [showBusinesses, setShowBusinesses] = useState(false)
  // Businesses placed in this zone by their address (SUNAT + OSM), next to the model's estimate.
  const [located, setLocated] = useState<{ h3: string; data: BusinessesResponse | null } | null>(null)
  useEffect(() => {
    let alive = true
    api
      .zoneBusinesses(zone.h3)
      .then((data) => alive && setLocated({ h3: zone.h3, data }))
      .catch(() => alive && setLocated({ h3: zone.h3, data: null }))
    return () => {
      alive = false
    }
  }, [zone.h3])
  const placed = located?.h3 === zone.h3 ? located.data : undefined
  const others = peers.filter((p) => p.h3 !== zone.h3)
  const marginRank = percentile(zone.annual_margin, others.map((p) => p.annual_margin))
  const gapRank = percentile(zone.gap, others.map((p) => p.gap))
  const top = drivers[0]
  const servedShare = zone.potential_p50 > 0 ? Math.min(100, (zone.served / zone.potential_p50) * 100) : 0
  const competition =
    zone.competitors === null
      ? null
      : zone.competitors === 0
        ? 'Sin competencia a 1 km'
        : `${zone.competitors} puntos de la competencia a 1 km`

  return (
    <aside className="drawer" aria-label={`Ficha completa de ${zone.name}`} aria-busy={pending || undefined}>
      <header className="drawer-head">
        <button className="btn ghost square" onClick={onBack} aria-label="Volver al mapa">
          ←
        </button>
        <div className="grow">
          <div className="sec">Ficha de zona{rank ? ` · n.º ${rank} del ranking` : ''}</div>
          <h2>{zone.name}</h2>
          <div className="meta-chips">
            <span>{zone.district}</span>
            <span>{formatMinutes(zone.minutes_to_branch)} de tu agencia</span>
            <span className={`level ${certainty.toLowerCase()}`}>Certeza {certainty.toLowerCase()}</span>
            {competition && <span>{competition}</span>}
          </div>
          {pending && <div className="zone-loading-hint" role="status">Cargando siguiente zona…</div>}
        </div>
      </header>

      <div className="drawer-body">
        <p className="summary">
          {zone.is_profitable ? (
            <>
              Hay <b>~{formatNumber(zone.gap)} clientes por captar</b> a {formatMinutes(zone.minutes_to_branch)} de tu agencia,
              con un margen estimado de <b>{thousands(zone.annual_margin)} al año</b>.
            </>
          ) : (
            <>
              Con el margen estimado ({thousands(zone.annual_margin)} al año) la zona <b>no es rentable</b> hoy, aunque
              tiene ~{formatNumber(zone.gap)} clientes por captar.
            </>
          )}
          {top && ` Lo que más pesa en su potencial: ${inSentence(DRIVER_LABELS[top.feature])} (${Math.round((Math.abs(top.contribution) / total) * 100)} %).`}
        </p>

        <section className="market">
          <div className="between">
            <span className="sec">Mercado de la zona</span>
            <span className="small">
              rango {formatNumber(zone.potential_p10)}–{formatNumber(zone.potential_p90)} · certeza {certainty.toLowerCase()}
            </span>
          </div>
          <div className="market-total">
            <b>~{formatNumber(zone.potential_p50)}</b> clientes potenciales
          </div>
          <div className="stack" role="img" aria-label={`${zone.served} ya atendidos y ${zone.gap} por captar`}>
            <i className="served" style={{ width: `${servedShare}%` }} />
            <i className="gap" style={{ width: `${100 - servedShare}%` }} />
          </div>
          <div className="stack-legend">
            <span title="Dato público, no sintético: el microcrédito por habitante de Trujillo (SBS) repartido por población y cercanía a bancos y cajeros. Es crédito de todas las entidades, no la cartera de la Caja.">
              <i className="served" /> {formatNumber(zone.served)} ya tienen crédito en el sistema
            </span>
            <span>
              <i className="gap" /> <b>{formatNumber(zone.gap)}</b> por captar
              {gapRank !== null && <em> · {compared(gapRank)}</em>}
            </span>
          </div>
        </section>

        <div className="kpis">
          <div className={`kpi tint ${zone.annual_margin >= 0 ? 'money' : 'loss'}`}>
            <small>
              <i className="ico" aria-hidden>S/</i>Margen ajustado
            </small>
            <b>{formatMargin(zone.annual_margin)}</b>
            <em>{marginRank !== null ? `al año · ${compared(marginRank)}` : 'al año, tras fondeo, gastos y pérdidas'}</em>
          </div>
          <div className="kpi tint people">
            <small>
              <i className="ico" aria-hidden>◉</i>Población
            </small>
            <b>{n(zone.population)}</b>
            <em>habitantes (Censo 2025)</em>
          </div>
          <button
            className="kpi tint biz kpi-btn"
            onClick={() => setShowBusinesses(true)}
            aria-label="Ver el detalle de los negocios formales de la zona"
          >
            <small>
              <i className="ico" aria-hidden>▣</i>Negocios
            </small>
            <b>~{n(zone.businesses)}</b>
            <em>
              estimados (SUNAT y OpenStreetMap)
              {placed && (
                <>
                  {' · '}
                  <strong>{formatNumber(placed.total)}</strong> ubicados por dirección
                  {placed.field.length > 0 && (
                    <>
                      {' · '}
                      <strong>{formatNumber(placed.field.length)}</strong> en campo
                    </>
                  )}
                </>
              )}
              {' · '}
              <u>Ver detalle</u>
            </em>
          </button>
        </div>

        <section className="block">
          <h3>{zone.is_profitable ? '¿Por qué es prioritaria?' : '¿Por qué no es prioritaria?'}</h3>
          <p className="small">Qué pesa más en el potencial que estima el modelo para esta zona.</p>
          {drivers.map((d) => (
            <div className="shap" key={d.feature}>
              <span className="l">{DRIVER_LABELS[d.feature]}</span>
              <span className="bar">
                <span
                  className={d.contribution > 0 ? 'b up' : 'b down'}
                  style={{ width: `${(Math.abs(d.contribution) / maxContribution) * 100}%` }}
                />
              </span>
              <span className={`v ${d.contribution > 0 ? 'up' : 'down'}`}>
                {d.contribution > 0 ? '▲ sube' : '▼ baja'} {Math.round((Math.abs(d.contribution) / total) * 100)} %
              </span>
            </div>
          ))}
        </section>

        <section className="block card-tint offer">
          <h3>
            Qué ofrecer <CatalogTag onOpen={onOpenCatalog} />
          </h3>
          <ul className="reasons">
            {zone.suggested_products.map((p, i) => (
              <li key={p}>
                <span className={i === 0 ? 'chip solid sm' : 'chip lock sm'}>{p}</span>
                <span className="why">{zone.product_reasons[p]}</span>
              </li>
            ))}
          </ul>
          {zone.suggested_products.length === 0 && (
            <p className="small empty-note">
              Ningún producto del catálogo cumple sus criterios en esta zona.{' '}
              {onOpenCatalog && (
                <button type="button" className="text-btn" onClick={onOpenCatalog}>
                  Revisar catálogo
                </button>
              )}
            </p>
          )}
        </section>

        {zone.capture_actions.length > 0 && (
          <section className="block card-tint capture">
            <h3>
              Cómo captarla <CatalogTag onOpen={onOpenCatalog} />
            </h3>
            <ol className="actions-list">
              {zone.capture_actions.map((a, i) => (
                <li key={a}>
                  <span className="num-badge">{i + 1}</span>
                  <span>
                    {a}
                    {zone.action_reasons[a] && <span className="why block-why">{zone.action_reasons[a]}</span>}
                  </span>
                </li>
              ))}
            </ol>
          </section>
        )}

        <details className="sources">
          <summary>Supuestos</summary>
          <p className="small">
            «Qué ofrecer» y «Cómo captarla» salen del catálogo de la Caja: cada producto o acción tiene
            criterios sobre las cifras de la zona (negocios, inclusión, competencia, distancia…). No son
            resultado del modelo.
          </p>
          {synthetic && <span className="warn">Cartera de la Caja: sintética y calibrada en el prototipo.</span>}
        </details>
      </div>

      <footer className="drawer-foot">
        <button className="btn primary grow" onClick={onDownload} disabled={pending}>
          Descargar ficha (PDF)
        </button>
        <button
          className="btn ghost grow"
          onClick={onCompare}
          disabled={pending || !compareWith}
          title={compareWith ? `Pide al asistente comparar con ${compareWith}` : undefined}
        >
          Comparar con la n.º {compareRank}
        </button>
      </footer>
      {showBusinesses && (
        <BusinessesModal
          h3={zone.h3}
          outline={zone.outline}
          zoneName={zone.name}
          estimate={zone.businesses}
          preloaded={placed ?? undefined}
          onChange={(data) => setLocated({ h3: zone.h3, data })}
          onClose={() => setShowBusinesses(false)}
        />
      )}
    </aside>
  )
}
