import { cellToBoundary } from 'h3-js'
import { useEffect, useMemo, useState } from 'react'
import { api, type Business, type BusinessesResponse, type GeocodeLevel } from '../api'
import { downloadText } from '../format'
import { csvRow } from './labels'
import { Modal } from './Modal'

const LEVEL_LABELS: Record<GeocodeLevel, string> = {
  puerta_osm: 'Puerta',
  calle_urbanizacion: 'Calle y urb.',
  calle: 'Calle',
  urbanizacion: 'Urbanización',
  google_calle: 'Calle (Google)',
  sin_ubicar: 'Sin ubicar',
}
const LEVEL_HELP: Record<GeocodeLevel, string> = {
  puerta_osm: 'El nombre coincide con un negocio de OpenStreetMap a menos de 300 m',
  calle_urbanizacion: 'Tramo de la calle más cercano a su urbanización',
  calle: 'Punto medio de una calle corta',
  urbanizacion: 'Centro de la urbanización (direcciones con Mz. y Lt.)',
  google_calle: 'Ubicado con Google Geocoding',
  sin_ubicar: 'No se pudo ubicar',
}
const LEVELS = Object.keys(LEVEL_LABELS) as GeocodeLevel[]

/** Formal businesses (SUNAT) placed in a zone: table, small map and CSV download. */
export function BusinessesModal({
  h3,
  zoneName,
  estimate,
  preloaded,
  onClose,
}: {
  h3: string
  zoneName: string
  estimate?: number | null
  preloaded?: BusinessesResponse
  onClose: () => void
}) {
  const [data, setData] = useState<BusinessesResponse | null>(preloaded ?? null)
  const [error, setError] = useState<string | null>(null)
  const [q, setQ] = useState('')
  const [onlyOwners, setOnlyOwners] = useState(false)
  const [hover, setHover] = useState<string | null>(null)

  useEffect(() => {
    if (preloaded) return
    api
      .zoneBusinesses(h3)
      .then(setData)
      .catch(() => setError('No se pudo cargar el detalle de negocios'))
  }, [h3, preloaded])

  const shown = useMemo(() => {
    const needle = q.trim().toLowerCase()
    return (data?.businesses ?? []).filter(
      (b) =>
        (!onlyOwners || b.is_natural_person) &&
        (!needle || `${b.name} ${b.ruc} ${b.address}`.toLowerCase().includes(needle)),
    )
  }, [data, q, onlyOwners])

  const exportCsv = () => {
    const head = ['RUC', 'Nombre o razón social', 'Dueño (solo RUC 10)', 'Dirección', 'Distrito', 'Precisión', 'Latitud', 'Longitud']
    const rows = shown.map((b) =>
      csvRow([b.ruc, b.name, b.owner_name, b.address, b.district, LEVEL_LABELS[b.geocode_level], b.lat, b.lng]),
    )
    downloadText(
      `nawi-negocios-${zoneName.replace(/[^\p{L}\p{N}]+/gu, '-').toLowerCase()}.csv`,
      ['# Fuente: padrón RUC de SUNAT (contribuyentes activos). Ubicación aproximada.', csvRow(head), ...rows].join('\n'),
    )
  }

  return (
    <Modal title={`Negocios formales · ${zoneName}`} kicker="Padrón RUC de SUNAT" wide onClose={onClose}>
      {error && <p className="error">{error}</p>}
      {!data && !error && <p className="small">Cargando…</p>}
      {data && (
        <div className="biz-layout">
          <div className="biz-side">
            <div className="stat-row">
              <div className="stat">
                <small>Registrados aquí</small>
                <b>{data.total.toLocaleString('es-PE')}</b>
              </div>
              <div className="stat">
                <small>Con dueño conocido</small>
                <b>{data.businesses.filter((b) => b.is_natural_person).length}</b>
              </div>
            </div>
            <MiniMap h3={h3} businesses={shown} hover={hover} />
            <ul className="biz-levels">
              {LEVELS.filter((l) => data.by_level[l]).map((l) => (
                <li key={l} title={LEVEL_HELP[l]}>
                  <i className={`dot lv-${l}`} /> {LEVEL_LABELS[l]} <b>{data.by_level[l]}</b>
                </li>
              ))}
            </ul>
            {estimate != null && (
              <p className="small">
                La ficha estima <b>{estimate.toLocaleString('es-PE')}</b> negocios: el total SUNAT del distrito
                repartido según dónde ubicamos sus negocios (y por edificios la parte que no se pudo ubicar), más
                OpenStreetMap. Aquí se listan los {data.total.toLocaleString('es-PE')} ubicados en la zona por su
                dirección.
              </p>
            )}
            <p className="small">
              Ubicación aproximada: SUNAT solo publica la dirección escrita, que ubicamos con calles y urbanizaciones de
              OpenStreetMap. El dueño solo se conoce en personas naturales (RUC 10); el padrón no trae representantes
              legales de empresas.
            </p>
          </div>
          <div className="biz-main">
            <div className="row wrap">
              <input
                className="search grow"
                placeholder="Buscar por nombre, RUC o dirección"
                value={q}
                onChange={(e) => setQ(e.target.value)}
              />
              <label className="radio">
                <input type="checkbox" checked={onlyOwners} onChange={(e) => setOnlyOwners(e.target.checked)} /> Solo con
                dueño
              </label>
              <button className="btn ghost" onClick={exportCsv} disabled={!shown.length}>
                Descargar CSV
              </button>
            </div>
            <div className="table-wrap biz-table">
              <table className="ztable">
                <thead>
                  <tr>
                    {['Negocio', 'Dueño', 'Dirección', 'Precisión'].map((h) => (
                      <th key={h}>
                        <span className="th">{h}</span>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {shown.slice(0, 300).map((b) => (
                    <Row key={b.ruc} b={b} onHover={setHover} />
                  ))}
                  {shown.length === 0 && (
                    <tr className="static">
                      <td colSpan={4} className="small">
                        Sin negocios que cumplan la búsqueda.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
            {shown.length > 300 && (
              <p className="small">Se muestran 300 de {shown.length}; el CSV los incluye todos.</p>
            )}
          </div>
        </div>
      )}
    </Modal>
  )
}

function Row({ b, onHover }: { b: Business; onHover: (ruc: string | null) => void }) {
  return (
    <tr className="static" onMouseEnter={() => onHover(b.ruc)} onMouseLeave={() => onHover(null)}>
      <td>
        <b>{b.name}</b>
        <div className="zd small mono">RUC {b.ruc}</div>
      </td>
      <td>{b.owner_name ?? <span className="small">—</span>}</td>
      <td className="small">
        {b.address}
        {b.district ? ` · ${b.district}` : ''}
      </td>
      <td>
        <span className={`level lv-${b.geocode_level}`} title={LEVEL_HELP[b.geocode_level]}>
          {LEVEL_LABELS[b.geocode_level]}
        </span>
      </td>
    </tr>
  )
}

/** The zone's hexagon with each business as a dot; no map tiles, so no cost. */
function MiniMap({ h3, businesses, hover }: { h3: string; businesses: Business[]; hover: string | null }) {
  const ring = cellToBoundary(h3) // [lat, lng]
  const lats = ring.map((p) => p[0])
  const lngs = ring.map((p) => p[1])
  const [minLat, maxLat, minLng, maxLng] = [Math.min(...lats), Math.max(...lats), Math.min(...lngs), Math.max(...lngs)]
  const size = 240
  const pad = 12
  const kx = Math.cos((((minLat + maxLat) / 2) * Math.PI) / 180)
  const span = Math.max((maxLng - minLng) * kx, maxLat - minLat)
  const x = (lng: number) => pad + (((lng - minLng) * kx) / span) * (size - 2 * pad)
  const y = (lat: number) => pad + ((maxLat - lat) / span) * (size - 2 * pad)
  const points = businesses.filter((b) => b.lat !== null && b.lng !== null)
  const active = points.find((b) => b.ruc === hover)
  return (
    <svg className="biz-map" viewBox={`0 0 ${size} ${size}`} role="img" aria-label={`${points.length} negocios en el mapa de la zona`}>
      <polygon className="hex" points={ring.map(([lat, lng]) => `${x(lng)},${y(lat)}`).join(' ')} />
      {points.map((b) => (
        <circle key={b.ruc} className={`pt lv-${b.geocode_level}`} cx={x(b.lng!)} cy={y(b.lat!)} r={2.4} />
      ))}
      {active && <circle className="pt-on" cx={x(active.lng!)} cy={y(active.lat!)} r={6} />}
    </svg>
  )
}
