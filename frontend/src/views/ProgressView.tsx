import { useEffect, useMemo, useState } from 'react'
import { api, type Activity, type ActivityOrigin, type ActivityResult, type Channel, type Progress, type ProgressResponse } from '../api'
import { Combobox } from '../components/filters/Combobox'
import { Popover } from '../components/filters/Popover'
import { CalendarIcon, ChevronIcon, FilterIcon, PhoneIcon, ResetIcon, StoreIcon } from '../components/icons'
import { initials, useSession } from '../session'
import { CHANNEL_LABELS, formatDate, formatDateTime, formatPct, formatSoles, RESULT_CLASS, RESULT_LABELS } from './labels'
import { LoadingState } from './LoadingState'

const PAGE_SIZE = 15
const RESULTS = Object.keys(RESULT_LABELS) as ActivityResult[]
const CHANNELS = Object.keys(CHANNEL_LABELS) as Channel[]
const PRESETS = [
  { label: 'Hoy', days: 0 },
  { label: 'Últimos 7 días', days: 6 },
  { label: 'Últimos 14 días', days: 13 },
]

/** yyyy-mm-dd in the browser's own time zone, the format `<input type="date">` uses. */
const isoDay = (d: Date) => d.toLocaleDateString('sv-SE')

/** Advisor: own progress. Leader: per advisor and team. Zonal head: per branch. */
export function ProgressView() {
  const { user } = useSession()
  const [data, setData] = useState<ProgressResponse | null>(null)
  const [progressError, setProgressError] = useState('')
  const [recent, setRecent] = useState<Activity[]>([])
  const [activitiesLoading, setActivitiesLoading] = useState(true)
  const [activitiesError, setActivitiesError] = useState('')
  const [result, setResult] = useState<ActivityResult | ''>('')
  const [channel, setChannel] = useState<Channel | ''>('')
  const [origin, setOrigin] = useState<ActivityOrigin | ''>('')
  const [from_, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [page, setPage] = useState(1)
  const [newestFirst, setNewestFirst] = useState(true)

  useEffect(() => {
    let current = true
    api.progress()
      .then((response) => { if (current) setData(response) })
      .catch(() => { if (current) setProgressError('No se pudo cargar el avance') })
    api.activities(200)
      .then((response) => { if (current) setRecent(response) })
      .catch(() => { if (current) setActivitiesError('No se pudieron cargar las gestiones') })
      .finally(() => { if (current) setActivitiesLoading(false) })
    return () => { current = false }
  }, [])

  const filtered = useMemo(() => {
    const rows = recent.filter((a) => {
      const day = isoDay(new Date(a.at))
      return (
        (!result || a.result === result) &&
        (!channel || a.channel === channel) &&
        (!origin || a.origin === origin) &&
        (!from_ || day >= from_) &&
        (!to || day <= to)
      )
    })
    const sign = newestFirst ? -1 : 1
    return [...rows].sort((a, b) => sign * (Date.parse(a.at) - Date.parse(b.at)) || sign * (a.id - b.id))
  }, [recent, result, channel, origin, from_, to, newestFirst])
  const active = Number(result !== '') + Number(channel !== '') + Number(origin !== '') + Number(from_ !== '' || to !== '')
  // Only the origins present (prospects appear only in old records).
  const origins = ORIGINS.filter((o) => recent.some((a) => a.origin === o))
  const reset = () => {
    setResult('')
    setChannel('')
    setOrigin('')
    setFrom('')
    setTo('')
    setPage(1)
  }
  const dateLabel =
    from_ || to ? `${from_ ? formatDate(from_) : '…'} – ${to ? formatDate(to) : '…'}` : 'Fecha'
  const pages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE))
  const current = Math.min(page, pages)
  const from = (current - 1) * PAGE_SIZE

  const title =
    user.role === 'asesor' ? 'Mi avance' : user.role === 'lider' ? `Avance del equipo · ${user.branch}` : `Avance por tienda · ${user.sede}`

  if (!data) return (
    <div className="page-grid progress-page">
      <section className="page-head"><div><span className="sec">Metas del mes</span><h1>{title}</h1></div></section>
      <section className="card panel" aria-busy={!progressError}>
        {progressError ? <p className="error" role="alert">{progressError}</p> : <LoadingState label="Cargando avance…" />}
      </section>
      <section className="card panel table-panel" aria-busy={!progressError}>
        {progressError ? <p className="small">El resumen no está disponible.</p> : <LoadingState label="Cargando gestiones…" />}
      </section>
    </div>
  )
  const t = data.total

  return (
    <div className="page-grid progress-page">
      <section className="page-head">
        <div>
          <span className="sec">{data.period} · metas del mes</span>
          <h1>{title}</h1>
          <p className="small">Gestiones y desembolsos frente a la meta. Incluye un historial sintético de dos semanas.</p>
        </div>
      </section>

      <section className="card panel data-loaded">
        <div className="person-card">
          <span className="avatar big">{initials(user.full_name)}</span>
          <div>
            <b>{user.full_name}</b>
            <small>
              {user.role_label} · {user.branch ?? user.sede}
            </small>
          </div>
        </div>
        <div className="person-facts">
          <div>
            <small>Avance</small>
            <b>{formatPct(t.pct)}</b>
          </div>
          <div>
            <small>Efectivas</small>
            <b>{t.effective}</b>
          </div>
          <div>
            <small>Solicitudes</small>
            <b>{t.applications}</b>
          </div>
          <div>
            <small>Desembolsos</small>
            <b>{t.disbursements}</b>
          </div>
        </div>
        <span className="sec">Avance hacia la meta</span>
        <Goal label="Gestiones" value={t.contacts} target={t.target_contacts} />
        <Goal label="Créditos desembolsados" value={t.disbursements} target={t.target_disbursements} />
        <Goal label="Monto desembolsado" value={t.disbursed_amount} target={t.target_amount} money />
        {t.portfolio_clients > 0 && (
          <Goal label="Clientes de la cartera gestionados" value={t.portfolio_reached} target={t.portfolio_clients} />
        )}
      </section>

      <section className="card panel table-panel data-loaded" aria-busy={activitiesLoading}>
        {user.role === 'jefe_zonal' && <ProgressTable title="Por tienda" first="Tienda" rows={data.branches} />}
        {user.role !== 'asesor' && data.teams.length > 0 && <ProgressTable title="Por equipo" first="Equipo" rows={data.teams} />}
        {user.role === 'lider' && <ProgressTable title="Por asesor" first="Asesor" rows={data.advisors} />}
        <span className="sec">Últimas gestiones</span>
        <div className="filterbar inline in-panel" aria-label="Filtros de gestiones">
          <div className="fb-row">
            <span className="fb-title">Filtros:</span>
            <Combobox
              icon={<FilterIcon size={16} />}
              label="Estado"
              heading="Estado"
              value={result}
              onChange={(v) => {
                setResult(v as ActivityResult | '')
                setPage(1)
              }}
              options={[
                { value: '', label: 'Todos los estados' },
                ...RESULTS.map((r) => ({ value: r, label: RESULT_LABELS[r] })),
              ]}
            />
            <Combobox
              icon={<PhoneIcon size={16} />}
              label="Canal"
              heading="Canal"
              value={channel}
              onChange={(v) => {
                setChannel(v as Channel | '')
                setPage(1)
              }}
              options={[{ value: '', label: 'Todos los canales' }, ...CHANNELS.map((c) => ({ value: c, label: CHANNEL_LABELS[c] }))]}
            />
            {origins.length > 1 && (
              <Combobox
                icon={<StoreIcon size={16} />}
                label="Origen"
                heading="Origen"
                value={origin}
                onChange={(v) => {
                  setOrigin(v as ActivityOrigin | '')
                  setPage(1)
                }}
                options={[
                  { value: '', label: 'Cartera y zona' },
                  ...origins.map((o) => ({ value: o, label: ORIGIN_LABELS[o] })),
                ]}
              />
            )}
            <Popover icon={<CalendarIcon size={16} />} label={dateLabel} width={320} title="Fecha de la gestión">
              <section className="pop-section">
                <span className="sec">Fecha de la gestión</span>
                <div className="chips travel">
                  <button
                    className={`chip ${!from_ && !to ? 'on' : ''}`}
                    onClick={() => {
                      setFrom('')
                      setTo('')
                      setPage(1)
                    }}
                  >
                    Todas
                  </button>
                  {PRESETS.map((pr) => {
                    const start = new Date()
                    start.setDate(start.getDate() - pr.days)
                    const on = from_ === isoDay(start) && to === isoDay(new Date())
                    return (
                      <button
                        key={pr.label}
                        className={`chip ${on ? 'on' : ''}`}
                        onClick={() => {
                          setFrom(isoDay(start))
                          setTo(isoDay(new Date()))
                          setPage(1)
                        }}
                      >
                        {pr.label}
                      </button>
                    )
                  })}
                </div>
                <div className="range-pair">
                  <label className="travel-num">
                    Desde
                    <input
                      type="date"
                      value={from_}
                      max={to || undefined}
                      onChange={(e) => {
                        setFrom(e.target.value)
                        setPage(1)
                      }}
                    />
                  </label>
                  <label className="travel-num">
                    Hasta
                    <input
                      type="date"
                      value={to}
                      min={from_ || undefined}
                      onChange={(e) => {
                        setTo(e.target.value)
                        setPage(1)
                      }}
                    />
                  </label>
                </div>
              </section>
            </Popover>
            {active > 0 && (
              <button className="btn ghost tool" onClick={reset}>
                <ResetIcon size={14} /> Restablecer · {active}
              </button>
            )}
            <span className="small fb-count">
              {activitiesLoading ? 'Cargando gestiones…' : `${filtered.length} ${filtered.length === 1 ? 'gestión' : 'gestiones'}`}
            </span>
          </div>
        </div>
        {activitiesError && <p className="error" role="alert">{activitiesError}</p>}
        <div className="table-wrap">
          <table className="ztable">
            <thead>
              <tr>
                <th aria-sort={newestFirst ? 'descending' : 'ascending'}>
                  <button
                    className="th-sort"
                    title={newestFirst ? 'Más recientes primero · clic para invertir' : 'Más antiguas primero · clic para invertir'}
                    onClick={() => {
                      setNewestFirst((v) => !v)
                      setPage(1)
                    }}
                  >
                    <span className="th">
                      Fecha <span className="arrow">{newestFirst ? '↓' : '↑'}</span>
                    </span>
                  </button>
                </th>
                {['Estado', 'Cliente o negocio', 'Canal', ...(user.role !== 'asesor' ? ['Asesor'] : []), 'Monto'].map((h) => (
                  <th key={h} className={h === 'Monto' ? 'n' : undefined}>
                    <span className="th">{h}</span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {activitiesLoading && <tr className="static"><td colSpan={user.role !== 'asesor' ? 6 : 5}><LoadingState label="Cargando gestiones…" /></td></tr>}
              {!activitiesLoading && filtered.slice(from, from + PAGE_SIZE).map((a) => (
                <tr key={a.id} className="static data-enter">
                  <td className="mono">{formatDateTime(a.at)}</td>
                  <td>
                    <span className={`level ${RESULT_CLASS[a.result]}`}>{RESULT_LABELS[a.result]}</span>
                  </td>
                  <td>
                    {a.person_name}
                    <div className="zd small">
                      {a.ruc ? `Negocio de la zona · RUC ${a.ruc}` : ORIGIN_LABELS[a.origin]}
                    </div>
                  </td>
                  <td>{CHANNEL_LABELS[a.channel]}</td>
                  {user.role !== 'asesor' && <td>{a.advisor_name}</td>}
                  <td className="n">{a.amount ? formatSoles(a.amount) : '—'}</td>
                </tr>
              ))}
              {!activitiesLoading && !activitiesError && filtered.length === 0 && (
                <tr className="static">
                  <td colSpan={user.role !== 'asesor' ? 6 : 5} className="small">
                    Sin gestiones con estos filtros.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
        {pages > 1 && <Pager page={current} pages={pages} from={from} size={PAGE_SIZE} total={filtered.length} onPage={setPage} />}
      </section>
    </div>
  )
}

function Goal({ label, value, target, money }: { label: string; value: number; target: number; money?: boolean }) {
  const pct = target ? Math.min(value / target, 1) : 0
  return (
    <div className="goal">
      <div className="between">
        <span>{label}</span>
        <b>
          {money ? formatSoles(value) : value} <span className="small">/ {money ? formatSoles(target) : target}</span>
        </b>
      </div>
      <div className="goal-bar" role="progressbar" aria-valuenow={Math.round(pct * 100)} aria-valuemin={0} aria-valuemax={100}>
        <i style={{ width: `${pct * 100}%` }} />
      </div>
    </div>
  )
}

function ProgressTable({ title, first, rows }: { title: string; first: string; rows: Progress[] }) {
  return (
    <>
      <span className="sec">{title}</span>
      <div className="table-wrap">
        <table className="ztable">
          <thead>
            <tr>
              {[first, 'Avance', 'Gestiones', 'Efectivas', 'Solicitudes', 'Desembolsos', 'Monto'].map((h, i) => (
                <th key={i} className={i ? 'n' : undefined}>
                  <span className="th">{h}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {[...rows].sort((a, b) => b.pct - a.pct).map((r) => (
              <tr key={r.key} className="static">
                <td>
                  <b>{r.label}</b>
                  {r.portfolio_clients > 0 && (
                    <div className="zd small">
                      cartera: {r.portfolio_reached} de {r.portfolio_clients} clientes gestionados
                    </div>
                  )}
                </td>
                <td className="n">
                  <span className="pct-cell">
                    <i style={{ width: `${r.pct * 100}%` }} />
                    {formatPct(r.pct)}
                  </span>
                </td>
                <td className="n">
                  {r.contacts}/{r.target_contacts}
                </td>
                <td className="n">{r.effective}</td>
                <td className="n">{r.applications}</td>
                <td className="n">
                  {r.disbursements}/{r.target_disbursements}
                </td>
                <td className="n">{formatSoles(r.disbursed_amount)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  )
}

/** Page numbers with previous / next, and which rows are on screen. */
function Pager(props: { page: number; pages: number; from: number; size: number; total: number; onPage: (n: number) => void }) {
  const { page, pages, onPage } = props
  // First, last and the pages around the current one; gaps become an ellipsis.
  const numbers = [...new Set([1, page - 1, page, page + 1, pages])].filter((n) => n >= 1 && n <= pages).sort((a, b) => a - b)
  return (
    <nav className="pager" aria-label="Paginación">
      <span className="small">
        {props.from + 1}–{Math.min(props.from + props.size, props.total)} de {props.total}
      </span>
      <div className="pager-nav">
        <button className="pager-btn" disabled={page === 1} onClick={() => onPage(page - 1)} aria-label="Página anterior">
          <span className="flip-left">
            <ChevronIcon size={14} />
          </span>
        </button>
        {numbers.map((n, i) => (
          <span key={n} className="pager-item">
            {i > 0 && n - numbers[i - 1] > 1 && <span className="pager-gap">…</span>}
            <button className={`pager-btn ${n === page ? 'on' : ''}`} aria-current={n === page ? 'page' : undefined} onClick={() => onPage(n)}>
              {n}
            </button>
          </span>
        ))}
        <button className="pager-btn" disabled={page === pages} onClick={() => onPage(page + 1)} aria-label="Página siguiente">
          <span className="flip-right">
            <ChevronIcon size={14} />
          </span>
        </button>
      </div>
    </nav>
  )
}

const ORIGINS: ActivityOrigin[] = ['cartera', 'zona', 'prospecto']
const ORIGIN_LABELS: Record<ActivityOrigin, string> = {
  cartera: 'Cliente de la cartera',
  zona: 'Negocio de la zona',
  prospecto: 'Potencial (RCC)',
}
