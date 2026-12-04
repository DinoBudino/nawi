import { cellToBoundary } from 'h3-js'
import { type FormEvent, Fragment, useEffect, useMemo, useState } from 'react'
import { Layer, Map, Source } from 'react-map-gl/maplibre'
import 'maplibre-gl/dist/maplibre-gl.css'
import {
  api,
  ApiError,
  type Activity,
  type Business,
  type BusinessesEstimate,
  type BusinessesResponse,
  type FieldBusiness,
  type GeocodeLevel,
  type UnplacedBusinessesResponse,
} from '../api'
import { OPEN_MAP_STYLE, OPEN_MAP_STYLE_DARK } from '../components/map/config'
import { DownloadIcon, FileCsvIcon } from '../components/icons'
import { Popover } from '../components/filters/Popover'
import { downloadText } from '../format'
import { useSession } from '../session'
import { ActivityForm, ActivityHistory } from './ActivityPanel'
import { csvRow, formatDate, formatDateTime, RESULT_CLASS, RESULT_LABELS } from './labels'
import { Modal } from './Modal'
import { LoadingState } from './LoadingState'

const LEVEL_LABELS: Record<GeocodeLevel, string> = {
  puerta_osm: 'Puerta',
  calle_urbanizacion: 'Calle y urb.',
  calle: 'Calle',
  urbanizacion: 'Urbanización',
  google_calle: 'Calle (Google)',
  sin_ubicar: 'Sin ubicar',
}
const LEVEL_HELP: Record<GeocodeLevel, string> = {
  puerta_osm: 'Su nombre coincide con un negocio de OpenStreetMap a menos de 300 m: es la puerta real',
  calle_urbanizacion: 'Sabemos la calle y la urbanización: el tramo de la calle dentro de ella',
  calle: 'Sabemos la calle, sin urbanización: el punto medio de una calle corta',
  urbanizacion: 'Dirección con Mz. y Lt., sin calle: el centro de la urbanización (el menos preciso)',
  google_calle: 'Ubicado con Google Geocoding',
  sin_ubicar: 'No se pudo ubicar',
}
/** Legend names, from most to least precise. */
const LEGEND_LABELS: Record<GeocodeLevel, string> = {
  puerta_osm: 'Puerta exacta',
  calle_urbanizacion: 'Calle en su urbanización',
  calle: 'Calle (punto medio)',
  urbanizacion: 'Solo urbanización (centro)',
  google_calle: 'Calle (Google)',
  sin_ubicar: 'Sin ubicar',
}
const LEVEL_COLORS: Record<GeocodeLevel, string> = {
  puerta_osm: '#1f9d55',
  calle_urbanizacion: '#2b7bb9',
  calle: '#6f5bb5',
  urbanizacion: '#8a8f98',
  google_calle: '#b7791f',
  sin_ubicar: '#8a8f98',
}
const FIELD_COLOR = '#d9480f'
const LEVELS = Object.keys(LEVEL_LABELS) as GeocodeLevel[]

/** Formal businesses (SUNAT) placed in a zone: table, small map and CSV download. */
export function BusinessesModal({
  h3,
  outline,
  zoneName,
  estimate,
  preloaded,
  onChange,
  onClose,
}: {
  h3: string
  /** The zone clipped at the coast, when it reaches the sea. */
  outline?: [number, number][] | null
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
  const [onlyPending, setOnlyPending] = useState(false)
  // The business whose activities are open (shown in place of the list, not as a second modal).
  const [managing, setManaging] = useState<Business | null>(null)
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
        (!onlyPending || !b.last_activity) &&
        (!needle || `${b.name} ${b.ruc} ${b.address}`.toLowerCase().includes(needle)),
    )
  }, [data, q, onlyOwners, onlyPending])

  const approximate = data?.by_level.urbanizacion ?? 0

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
      `nawi-negocios-${fileName(zoneName)}.csv`,
      ['# Fuente: padrón RUC de SUNAT (contribuyentes activos, domicilio fiscal). Ubicación aproximada.', csvRow(head), ...rows, ...fieldRows].join('\n'),
    )
  }

  return (
    <Modal title={`Empresas registradas · ${zoneName}`} kicker="Padrón RUC de SUNAT" wide onClose={onClose}>
      {error && <p className="error">{error}</p>}
      {!data && !error && <LoadingState label="Cargando empresas…" />}
      {data && managing && (
        <BusinessActivities
          h3={h3}
          business={managing}
          canRecord={!!data.can_record}
          onBack={() => setManaging(null)}
          onRecorded={() => void reload()}
        />
      )}
      {data && !managing && (
        <div className="biz-layout">
          <div className="stat-row biz-stats">
            <div className="stat">
              <small>Ubicados en la zona</small>
              <b>{(data.total - approximate).toLocaleString('es-PE')}</b>
            </div>
            {approximate > 0 && (
              <div className="stat">
                <small>Aproximados (solo urbanización)</small>
                <b>{approximate.toLocaleString('es-PE')}</b>
              </div>
            )}
            <div className="stat">
              <small>Con dueño conocido</small>
              <b>{data.businesses.filter((b) => b.owner_name).length}</b>
            </div>
            <div className="stat">
              <small>Registrados en campo</small>
              <b>{data.field.length}</b>
            </div>
          </div>
          <div className="biz-side">
            <MiniMap h3={h3} outline={outline} businesses={shown} field={data.field} hover={hover} />
            <ul className="biz-levels">
              {LEVELS.filter((l) => data.by_level[l]).map((l) => (
                <li key={l}>
                  <i className={`dot lv-${l}`} />
                  <span>
                    {LEGEND_LABELS[l]}
                    <small>{LEVEL_HELP[l]}</small>
                  </span>
                  <b>{data.by_level[l]}</b>
                </li>
              ))}
              {data.field.length > 0 && (
                <li>
                  <i className="dot lv-campo" />
                  <span>
                    Registrado en campo
                    <small>Negocio anotado por un asesor (con su ubicación, si la dio)</small>
                  </span>
                  <b>{data.field.length}</b>
                </li>
              )}
            </ul>
            {data.estimate ? (
              <EstimateBreakdown estimate={data.estimate} approximate={approximate} />
            ) : (
              estimate != null && (
                <p className="small">
                  La ficha estima ~{estimate.toLocaleString('es-PE')}: suma además los negocios del distrito que no se
                  pudieron ubicar y los de OpenStreetMap.
                </p>
              )
            )}
            <p className="small">
              Son empresas con su <b>domicilio fiscal</b> en la zona, no necesariamente tiendas: varias pueden declarar
              la misma oficina. Las bodegas y negocios de personas naturales casi no aparecen, porque SUNAT no publica su
              dirección. Ubicación aproximada: SUNAT solo publica la dirección escrita, que ubicamos con calles y urbanizaciones de
              OpenStreetMap. SUNAT solo da el dueño de personas naturales (RUC 10); el de las empresas y los negocios
              informales los completan los asesores en campo.
            </p>
          </div>
          <div className="biz-main">
            <div className="row wrap biz-toolbar">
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
              <label className="radio" title="Negocios con los que nadie del equipo registró una gestión">
                <input type="checkbox" checked={onlyPending} onChange={(e) => setOnlyPending(e.target.checked)} /> Sin
                gestionar
              </label>
              <Popover icon={<DownloadIcon size={18} />} label="Descargar negocios" title="Descargar negocios" width={140} className="biz-download" iconOnly disabled={!shown.length}>
                {(close) => <button className="biz-format-option" onClick={() => { exportCsv(); close() }}><FileCsvIcon size={17} /> CSV</button>}
              </Popover>
            </div>
            <div className="table-wrap biz-table">
              <table className="ztable">
                <thead>
                  <tr>
                    {['Negocio', 'Gestión', 'Dueño', 'Dirección', 'Precisión'].map((h) => (
                      <th key={h}>
                        <span className="th">{h}</span>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {shown.slice(0, 300).map((b, i, rows) => (
                    <Fragment key={b.ruc}>
                      {b.geocode_level === 'urbanizacion' && rows[i - 1]?.geocode_level !== 'urbanizacion' && (
                        <tr className="static biz-group">
                          <td colSpan={5}>
                            <b>Aproximados · {approximate.toLocaleString('es-PE')}</b>
                            <span className="small">
                              {' '}
                              Solo sabemos su urbanización, no la cuadra: la ficha cuenta una parte aquí y el resto en
                              las 6 zonas vecinas.
                            </span>
                          </td>
                        </tr>
                      )}
                      <Row b={b} onHover={setHover} canRecord={!!data.can_record} onManage={setManaging} />
                    </Fragment>
                  ))}
                  {shown.length === 0 && (
                    <tr className="static">
                      <td colSpan={5} className="small">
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
            {data.unplaced_in_district > 0 && (
              <UnplacedSection h3={h3} district={data.district} count={data.unplaced_in_district} />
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

/** One business of the zone: its data, the team's activities with it and, for an advisor of
 *  the zone, the form to record a new one. Shown inside the businesses modal. */
function BusinessActivities({
  h3,
  business: b,
  canRecord,
  onBack,
  onRecorded,
}: {
  h3: string
  business: Business
  canRecord: boolean
  onBack: () => void
  onRecorded: () => void
}) {
  const [rows, setRows] = useState<Activity[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [version, setVersion] = useState(0)
  useEffect(() => {
    api
      .businessActivities(h3, b.ruc)
      .then(setRows)
      .catch((e: unknown) => setError(e instanceof ApiError ? (e.detail ?? e.message) : 'No se pudieron cargar las gestiones'))
  }, [h3, b.ruc, version])
  return (
    <div className="biz-manage">
      <button className="btn ghost biz-back" onClick={onBack}>
        ← Volver a la lista
      </button>
      <section className="block">
        <h3>{b.name}</h3>
        <dl className="facts">
          <div>
            <dt>RUC</dt>
            <dd className="mono">{b.ruc}</dd>
          </div>
          <div>
            <dt>Dueño</dt>
            <dd>{b.owner_name ?? '—'}</dd>
          </div>
          <div>
            <dt>Dirección (domicilio fiscal)</dt>
            <dd>
              {b.address}
              {b.district ? ` · ${b.district}` : ''}
            </dd>
          </div>
        </dl>
      </section>
      {canRecord && (
        <ActivityForm
          target={{ ruc: b.ruc }}
          onRecorded={() => {
            setVersion((v) => v + 1)
            onRecorded()
          }}
        />
      )}
      {error && <p className="error">{error}</p>}
      {rows ? (
        <ActivityHistory rows={rows} empty="Nadie del equipo ha registrado gestiones con este negocio." />
      ) : (
        !error && <LoadingState label="Cargando gestiones…" />
      )}
    </div>
  )
}

/** How the zone card's figure adds up, line by line, so the card and this list agree. */
function EstimateBreakdown({ estimate: e, approximate }: { estimate: BusinessesEstimate; approximate: number }) {
  const n = (value: number) => Math.round(value).toLocaleString('es-PE')
  const lines: [string, number, string][] = [
    ['Ubicados en la zona', e.located, 'por su puerta o su calle'],
    [
      'Parte de los aproximados',
      e.approximate,
      approximate > 0
        ? `los ${n(approximate)} de esta zona y los de sus vecinas se reparten entre 7 zonas`
        : 'de las urbanizaciones vecinas, repartidos entre 7 zonas',
    ],
    ['Parte de los no ubicados', e.unplaced, 'negocios del distrito sin ubicar, repartidos por edificios'],
    ['OpenStreetMap', e.osm, 'negocios del mapa, sumados aparte'],
  ]
  return (
    <div className="biz-estimate">
      <p className="small">
        <b>Cómo se llega a los ~{n(e.estimate)} de la ficha</b>
      </p>
      <table>
        <tbody>
          {lines.map(([label, value, help]) => (
            <tr key={label}>
              <td>
                {label}
                <small>{help}</small>
              </td>
              <td className="mono">{n(value)}</td>
            </tr>
          ))}
          <tr className="total">
            <td>Estimado en la ficha</td>
            <td className="mono">~{n(e.estimate)}</td>
          </tr>
        </tbody>
      </table>
    </div>
  )
}

function Row({
  b,
  onHover,
  canRecord,
  onManage,
}: {
  b: Business
  onHover: (ruc: string | null) => void
  canRecord: boolean
  onManage: (b: Business) => void
}) {
  const last = b.last_activity
  return (
    <tr className="static" onMouseEnter={() => onHover(b.ruc)} onMouseLeave={() => onHover(null)}>
      <td>
        <b>{b.name}</b>
        <div className="zd small mono">RUC {b.ruc}</div>
      </td>
      <td className="biz-activity">
        {last && (
          <button className="biz-last" onClick={() => onManage(b)} title="Ver las gestiones con este negocio">
            <span className={`level ${RESULT_CLASS[last.result]}`}>{RESULT_LABELS[last.result]}</span>
            <small>
              {formatDate(last.at)} · {last.advisor_name}
              {last.count > 1 ? ` · ${last.count} gestiones` : ''}
            </small>
          </button>
        )}
        {canRecord && (
          <button className="btn ghost biz-record" onClick={() => onManage(b)}>
            Registrar gestión
          </button>
        )}
        {!last && !canRecord && <span className="small">—</span>}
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

/** The zone on a real street map (OpenFreeMap: free, no key) with each business as a dot. */
function MiniMap({
  h3,
  outline,
  businesses,
  field,
  hover,
}: {
  h3: string
  outline?: [number, number][] | null
  businesses: Business[]
  field: FieldBusiness[]
  hover: string | null
}) {
  const ring = (outline?.length ? outline : cellToBoundary(h3, true)) as [number, number][] // [lng, lat]
  const lngs = ring.map((p) => p[0])
  const lats = ring.map((p) => p[1])
  const pad = 0.0015
  const bounds: [[number, number], [number, number]] = [
    [Math.min(...lngs) - pad, Math.min(...lats) - pad],
    [Math.max(...lngs) + pad, Math.max(...lats) + pad],
  ]
  const dark = document.documentElement.dataset.theme === 'dark'
  const hexagon = useMemo(() => {
    const closed = (outline?.length ? outline : cellToBoundary(h3, true)) as [number, number][]
    return {
      type: 'Feature' as const,
      properties: {},
      geometry: { type: 'Polygon' as const, coordinates: [[...closed, closed[0]]] },
    }
  }, [h3, outline])
  const points = useMemo(
    () => ({
      type: 'FeatureCollection' as const,
      features: [
        ...businesses
          .filter((b) => b.lat !== null && b.lng !== null)
          .map((b) => ({
            type: 'Feature' as const,
            properties: { id: b.ruc, color: LEVEL_COLORS[b.geocode_level] },
            geometry: { type: 'Point' as const, coordinates: [b.lng!, b.lat!] },
          })),
        ...field
          .filter((f) => f.lat !== null && f.lng !== null)
          .map((f) => ({
            type: 'Feature' as const,
            properties: { id: `f${f.id}`, color: FIELD_COLOR },
            geometry: { type: 'Point' as const, coordinates: [f.lng!, f.lat!] },
          })),
      ],
    }),
    [businesses, field],
  )
  return (
    <div className="biz-map" role="img" aria-label={`Mapa de la zona con ${points.features.length} negocios`}>
      <Map
        key={h3}
        initialViewState={{ bounds, fitBoundsOptions: { padding: 8 } }}
        mapStyle={dark ? OPEN_MAP_STYLE_DARK : OPEN_MAP_STYLE}
        attributionControl={{ compact: true }}
        dragRotate={false}
        touchPitch={false}
        style={{ width: '100%', height: '100%' }}
        // Keep the credits folded behind their «i» button: open they cover a third of the map.
        onLoad={(e) => e.target.getContainer().querySelector('.maplibregl-compact-show')?.classList.remove('maplibregl-compact-show')}
      >
        <Source id="zone" type="geojson" data={hexagon}>
          <Layer id="zone-fill" type="fill" paint={{ 'fill-color': '#d62a20', 'fill-opacity': 0.08 }} />
          <Layer id="zone-line" type="line" paint={{ 'line-color': '#d62a20', 'line-width': 2 }} />
        </Source>
        <Source id="businesses" type="geojson" data={points}>
          <Layer
            id="businesses-dots"
            type="circle"
            paint={{
              'circle-radius': 3.5,
              'circle-color': ['get', 'color'],
              'circle-stroke-color': '#ffffff',
              'circle-stroke-width': 0.8,
            }}
          />
          <Layer
            id="businesses-hover"
            type="circle"
            filter={['==', ['get', 'id'], hover ?? '']}
            paint={{
              'circle-radius': 8,
              'circle-color': 'rgba(0,0,0,0)',
              'circle-stroke-color': dark ? '#ffffff' : '#1d1d1f',
              'circle-stroke-width': 2,
            }}
          />
        </Source>
      </Map>
    </div>
  )
}

const fileName = (text: string) => text.replace(/[^\p{L}\p{N}]+/gu, '-').toLowerCase()

/** The district's businesses that could not be placed: any of them may be in this zone. */
function UnplacedSection({ h3, district, count }: { h3: string; district: string | null; count: number }) {
  const [open, setOpen] = useState(false)
  const [data, setData] = useState<UnplacedBusinessesResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [q, setQ] = useState('')
  const where = district ?? 'este distrito'

  useEffect(() => {
    if (!open || data) return
    api
      .unplacedBusinesses(h3)
      .then(setData)
      .catch(() => setError('No se pudo cargar la lista'))
  }, [open, data, h3])

  const shown = useMemo(() => {
    const needle = q.trim().toLowerCase()
    return (data?.businesses ?? []).filter(
      (b) => !needle || `${b.name} ${b.ruc} ${b.address}`.toLowerCase().includes(needle),
    )
  }, [data, q])

  const exportCsv = () =>
    downloadText(
      `nawi-sin-ubicar-${fileName(where)}.csv`,
      [
        `# Negocios activos de ${where} (padrón RUC de SUNAT) cuya dirección no se pudo ubicar en el mapa.`,
        csvRow(['RUC', 'Nombre o razón social', 'Dueño', 'Fuente del dueño', 'Dirección']),
        ...shown.map((b) => csvRow([b.ruc, b.name, b.owner_name, b.owner_source, b.address])),
      ].join('\n'),
    )

  return (
    <section className="field-biz">
      <span className="sec">Sin ubicar en {where} · {count.toLocaleString('es-PE')}</span>
      <p className="small">
        {count.toLocaleString('es-PE')} negocios de {where} no se pudieron ubicar: su dirección no coincide con calles ni
        urbanizaciones de OpenStreetMap. Pueden estar en esta zona o en otra del distrito; si encuentras uno en campo,
        regístralo abajo con su RUC.
      </p>
      {!open ? (
        <button type="button" className="btn ghost" onClick={() => setOpen(true)}>
          Ver lista
        </button>
      ) : (
        <>
          {error && <p className="error">{error}</p>}
          {!data && !error && <LoadingState label="Cargando negocios…" />}
          {data && (
            <>
              <div className="row wrap">
                <input
                  className="search grow"
                  placeholder="Buscar por nombre, RUC o dirección"
                  value={q}
                  onChange={(e) => setQ(e.target.value)}
                />
                <button className="btn ghost" onClick={exportCsv} disabled={!shown.length}>
                  Descargar CSV
                </button>
              </div>
              <div className="table-wrap biz-table">
                <table className="ztable">
                  <thead>
                    <tr>
                      {['Negocio', 'Dueño', 'Dirección escrita'].map((h) => (
                        <th key={h}>
                          <span className="th">{h}</span>
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {shown.slice(0, 200).map((b) => (
                      <tr key={b.ruc} className="static">
                        <td>
                          <b>{b.name}</b>
                          <div className="zd small mono">RUC {b.ruc}</div>
                        </td>
                        <td>{b.owner_name ?? <span className="small">—</span>}</td>
                        <td className="small">{b.address || '—'}</td>
                      </tr>
                    ))}
                    {shown.length === 0 && (
                      <tr className="static">
                        <td colSpan={3} className="small">
                          Sin negocios que cumplan la búsqueda.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
              {shown.length > 200 && (
                <p className="small">Se muestran 200 de {shown.length.toLocaleString('es-PE')}; el CSV los incluye todos.</p>
              )}
            </>
          )}
        </>
      )}
    </section>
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
