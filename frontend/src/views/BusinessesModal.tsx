import { cellToBoundary } from 'h3-js'
import { type FormEvent, useEffect, useMemo, useState } from 'react'
import { api, ApiError, type Business, type BusinessesResponse, type FieldBusiness, type GeocodeLevel } from '../api'
import { downloadText } from '../format'
import { useSession } from '../session'
import { csvRow, formatDateTime } from './labels'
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
  onChange,
  onClose,
}: {
  h3: string
  zoneName: string
  estimate?: number | null
  preloaded?: BusinessesResponse
  onChange?: (data: BusinessesResponse) => void
  onClose: () => void
}) {
  const { user } = useSession()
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

  const reload = () =>
    api.zoneBusinesses(h3).then((d) => {
      setData(d)
      onChange?.(d)
    })

  const shown = useMemo(() => {
    const needle = q.trim().toLowerCase()
    return (data?.businesses ?? []).filter(
      (b) =>
        (!onlyOwners || b.owner_name) &&
        (!needle || `${b.name} ${b.ruc} ${b.address}`.toLowerCase().includes(needle)),
    )
  }, [data, q, onlyOwners])

  const exportCsv = () => {
    const head = ['RUC', 'Nombre o razón social', 'Dueño', 'Fuente del dueño', 'Dirección', 'Distrito', 'Precisión', 'Latitud', 'Longitud']
    const rows = shown.map((b) =>
      csvRow([b.ruc, b.name, b.owner_name, b.owner_source, b.address, b.district, LEVEL_LABELS[b.geocode_level], b.lat, b.lng]),
    )
    const field = data?.field ?? []
    const fieldRows = field.length
      ? [
          '',
          '# Registrados en campo por los asesores',
          csvRow(['RUC (vacío = informal)', 'Nombre', 'Dueño o encargado', 'Giro', 'Notas', 'Registrado por', 'Fecha', 'Latitud', 'Longitud']),
          ...field.map((f) =>
            csvRow([f.ruc, f.name, f.owner_name, f.activity, f.notes, f.advisor_name, f.at.slice(0, 10), f.lat, f.lng]),
          ),
        ]
      : []
    downloadText(
      `nawi-negocios-${zoneName.replace(/[^\p{L}\p{N}]+/gu, '-').toLowerCase()}.csv`,
      ['# Fuente: padrón RUC de SUNAT (contribuyentes activos). Ubicación aproximada.', csvRow(head), ...rows, ...fieldRows].join('\n'),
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
                <b>{data.businesses.filter((b) => b.owner_name).length}</b>
              </div>
              <div className="stat">
                <small>Registrados en campo</small>
                <b>{data.field.length}</b>
              </div>
            </div>
            <MiniMap h3={h3} businesses={shown} field={data.field} hover={hover} />
            <ul className="biz-levels">
              {LEVELS.filter((l) => data.by_level[l]).map((l) => (
                <li key={l} title={LEVEL_HELP[l]}>
                  <i className={`dot lv-${l}`} /> {LEVEL_LABELS[l]} <b>{data.by_level[l]}</b>
                </li>
              ))}
            </ul>
            {estimate != null && (
              <p className="small">
                <b>¿Por qué la ficha dice ~{estimate.toLocaleString('es-PE')} y aquí hay{' '}
                {data.total.toLocaleString('es-PE')}?</b> La lista cuenta cada negocio cuya dirección cae en la zona.
                {(data.by_level.urbanizacion ?? 0) > 0 && (
                  <>
                    {' '}
                    De ellos, {(data.by_level.urbanizacion ?? 0).toLocaleString('es-PE')} se ubicaron solo por el centro
                    de su urbanización; como no sabemos en qué cuadra están, la estimación los reparte entre esta zona y
                    sus 6 vecinas.
                  </>
                )}{' '}
                La estimación suma además, repartidos por edificios, los negocios del distrito que no se pudieron
                ubicar, y los de OpenStreetMap.
              </p>
            )}
            <p className="small">
              Ubicación aproximada: SUNAT solo publica la dirección escrita, que ubicamos con calles y urbanizaciones de
              OpenStreetMap. SUNAT solo da el dueño de personas naturales (RUC 10); el de las empresas y los negocios
              informales los completan los asesores en campo.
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
            <FieldSection
              h3={h3}
              records={data.field}
              canRecord={user.role !== 'jefe_zonal'}
              canDelete={(f) => user.role === 'lider' || f.advisor_name === user.full_name}
              onChanged={reload}
            />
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
      <td>
        {b.owner_name ?? <span className="small">—</span>}
        {b.owner_source === 'campo' && (
          <span className="level lv-campo" title="Registrado por un asesor en campo">
            campo
          </span>
        )}
      </td>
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
function MiniMap({
  h3,
  businesses,
  field,
  hover,
}: {
  h3: string
  businesses: Business[]
  field: FieldBusiness[]
  hover: string | null
}) {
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
      {field
        .filter((f) => f.lat !== null && f.lng !== null)
        .map((f) => (
          <rect key={`f${f.id}`} className="pt lv-campo" x={x(f.lng!) - 3} y={y(f.lat!) - 3} width={6} height={6} />
        ))}
      {active && <circle className="pt-on" cx={x(active.lng!)} cy={y(active.lat!)} r={6} />}
    </svg>
  )
}

/** Businesses found by advisors: informal ones (no RUC) and owners SUNAT does not publish. */
function FieldSection({
  h3,
  records,
  canRecord,
  canDelete,
  onChanged,
}: {
  h3: string
  records: FieldBusiness[]
  canRecord: boolean
  canDelete: (f: FieldBusiness) => boolean
  onChanged: () => Promise<void>
}) {
  const [formal, setFormal] = useState(false)
  const [name, setName] = useState('')
  const [ruc, setRuc] = useState('')
  const [owner, setOwner] = useState('')
  const [activity, setActivity] = useState('')
  const [notes, setNotes] = useState('')
  const [point, setPoint] = useState<{ lat: number; lng: number } | null>(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<string | null>(null)

  const locate = () => {
    if (!navigator.geolocation) return setMessage('Este equipo no da su ubicación')
    navigator.geolocation.getCurrentPosition(
      (p) => setPoint({ lat: p.coords.latitude, lng: p.coords.longitude }),
      () => setMessage('No se pudo leer la ubicación'),
      { enableHighAccuracy: true, timeout: 10_000 },
    )
  }

  const submit = (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setMessage(null)
    api
      .recordFieldBusiness(h3, {
        name: name.trim(),
        ruc: formal ? ruc.trim() : null,
        owner_name: owner.trim() || null,
        activity: activity.trim() || null,
        notes: notes.trim() || null,
        lat: point?.lat ?? null,
        lng: point?.lng ?? null,
      })
      .then(onChanged)
      .then(() => {
        setMessage('Negocio registrado')
        setName('')
        setRuc('')
        setOwner('')
        setActivity('')
        setNotes('')
        setPoint(null)
      })
      .catch((err: unknown) => setMessage(err instanceof ApiError ? (err.detail ?? err.message) : 'Error'))
      .finally(() => setBusy(false))
  }

  const remove = (id: number) => {
    api
      .deleteFieldBusiness(id)
      .then(onChanged)
      .catch((err: unknown) => setMessage(err instanceof ApiError ? (err.detail ?? err.message) : 'Error'))
  }

  return (
    <section className="field-biz">
      <span className="sec">Registrados en campo · {records.length}</span>
      {records.length > 0 && (
        <ul className="history">
          {records.map((f) => (
            <li key={f.id}>
              <span className="mono small">{formatDateTime(f.at)}</span>
              <b>
                {f.name}{' '}
                <span className={`level ${f.is_formal ? 'neutral' : 'lv-campo'}`}>
                  {f.is_formal ? `RUC ${f.ruc}` : 'informal'}
                </span>
              </b>
              <span className="small">
                {[f.owner_name && `Dueño: ${f.owner_name}`, f.activity, f.notes, `por ${f.advisor_name}`]
                  .filter(Boolean)
                  .join(' · ')}
                {canDelete(f) && (
                  <>
                    {' · '}
                    <button type="button" className="link-btn" onClick={() => remove(f.id)}>
                      Borrar
                    </button>
                  </>
                )}
              </span>
            </li>
          ))}
        </ul>
      )}
      {canRecord && (
        <form className="activity-form" onSubmit={submit}>
          <h3>Registrar negocio encontrado en campo</h3>
          <div className="row wrap">
            <label className="radio">
              <input type="radio" checked={!formal} onChange={() => setFormal(false)} /> Informal (sin RUC)
            </label>
            <label className="radio">
              <input type="radio" checked={formal} onChange={() => setFormal(true)} /> Formal: anotar su dueño
            </label>
          </div>
          <div className="row wrap">
            <label className="field grow">
              <span className="label">Nombre del negocio</span>
              <input className="search" required minLength={2} maxLength={120} value={name} onChange={(e) => setName(e.target.value)} />
            </label>
            {formal && (
              <label className="field">
                <span className="label">RUC</span>
                <input
                  className="search mono"
                  required
                  inputMode="numeric"
                  pattern="(10|15|17|20)[0-9]{9}"
                  title="11 dígitos, empieza en 10, 15, 17 o 20"
                  value={ruc}
                  onChange={(e) => setRuc(e.target.value.replace(/\D/g, '').slice(0, 11))}
                />
              </label>
            )}
            <label className="field grow">
              <span className="label">Dueño o encargado</span>
              <input className="search" maxLength={120} value={owner} onChange={(e) => setOwner(e.target.value)} />
            </label>
            <label className="field">
              <span className="label">Giro</span>
              <input
                className="search"
                maxLength={80}
                placeholder="bodega, taller…"
                value={activity}
                onChange={(e) => setActivity(e.target.value)}
              />
            </label>
            <label className="field grow">
              <span className="label">Nota</span>
              <input className="search" maxLength={500} value={notes} onChange={(e) => setNotes(e.target.value)} />
            </label>
          </div>
          <div className="row wrap">
            <button type="button" className="btn ghost" onClick={locate}>
              {point ? `Ubicación: ${point.lat.toFixed(5)}, ${point.lng.toFixed(5)}` : 'Usar mi ubicación (opcional)'}
            </button>
            <button className="btn primary" disabled={busy}>
              {busy ? 'Guardando…' : 'Guardar negocio'}
            </button>
            {message && (
              <span className="small" role="status">
                {message}
              </span>
            )}
          </div>
        </form>
      )}
    </section>
  )
}
