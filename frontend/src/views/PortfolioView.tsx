import { useEffect, useState } from 'react'
import { api, type AccountingStatus, type PortfolioFilters, type PortfolioResponse, type PortfolioRow } from '../api'
import { downloadText } from '../format'
import { MultiSelect } from '../components/filters/MultiSelect'
import { Combobox } from '../components/filters/Combobox'
import { useSession } from '../session'
import { csvRow, formatDate, formatPct, formatSoles, STATUS_CLASS, STATUS_LABELS } from './labels'
import { PersonModal } from './PersonModal'
import { ModalPresence } from './ModalPresence'
import { LoadingState } from './LoadingState'
import { PRODUCT_GROUPS } from './products'

const STATUSES = Object.keys(STATUS_LABELS) as AccountingStatus[]
const EMPTY: PortfolioFilters = {}

/** Clients of the (synthetic) portfolio, with filters that apply only to them. */
export function PortfolioView() {
  const { user } = useSession()
  const [filters, setFilters] = useState<PortfolioFilters>(EMPTY)
  const [dateKind, setDateKind] = useState<DateKind | ''>('')
  const [data, setData] = useState<PortfolioResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [open, setOpen] = useState<string | null>(null)
  const [version, setVersion] = useState(0)

  useEffect(() => {
    let current = true
    const timer = window.setTimeout(() => {
      api
        .portfolio(filters)
        .then((r) => {
          if (!current) return
          setData(r)
          setError(null)
        })
        .catch(() => { if (current) setError('No se pudo cargar la cartera') })
        .finally(() => { if (current) setLoading(false) })
    }, 250)
    return () => { current = false; window.clearTimeout(timer) }
  }, [filters, version])

  const set = (patch: Partial<PortfolioFilters>) => {
    setLoading(true)
    setFilters((f) => ({ ...f, ...patch }))
  }
  const changeDateKind = (next: DateKind | '') => {
    if (next === dateKind) return
    const from = dateKind ? filters[`${dateKind}_from`] ?? null : null
    const to = dateKind ? filters[`${dateKind}_to`] ?? null : null
    setDateKind(next)
    if (dateKind && (from || to)) {
      set({ ...datePatch(dateKind, null, null), ...(next ? datePatch(next, from, to) : {}) })
    }
  }
  const active = Object.values(filters).filter((v) => v !== null && v !== undefined && v !== '' && !(Array.isArray(v) && !v.length)).length

  const [advisors, setAdvisors] = useState<[number, string][]>([])
  useEffect(() => {
    if (user.role !== 'lider') return
    api.assignments().then((r) => setAdvisors(r.advisors.map((a) => [a.id, a.full_name])))
      .catch(() => setError('No se pudo cargar la lista de asesores'))
  }, [user.role])

  const exportCsv = () => {
    if (!data) return
    const head = [
      'Nombre', 'DNI', 'Teléfono', 'Operación', 'N.º cuenta', 'Cuenta del crédito', 'Producto', 'Saldo',
      'Saldo vigente', 'Saldo vencido', 'Saldo judicial', 'Saldo refinanciado', 'Estado', 'Cuota', 'Tasa TEA %',
      'Fecha desembolso', 'Cuotas pagadas', 'Plazo', 'Días de atraso', 'Fecha cancelación', 'Asesor', 'Tienda', 'Sede',
    ] // fmt: skip
    const rows = data.clients.map((c) =>
      csvRow([
        c.full_name, c.dni, c.phone, c.operation, c.account_number, c.ledger_account, c.product, c.balance,
        c.balance_current, c.balance_overdue, c.balance_judicial, c.balance_refinanced,
        STATUS_LABELS[c.accounting_status], c.installment_amount, c.interest_rate, c.disbursed_on,
        c.installments_paid, c.term_installments, c.days_past_due, c.cancelled_on, c.advisor_name, c.branch, c.sede,
      ]),
    )
    downloadText('nawi-cartera-sintetica.csv', ['# Datos sintéticos: personas inventadas', csvRow(head), ...rows].join('\n'))
  }

  return (
    <div className="page-grid">
      <section className="page-head">
        <div>
          <span className="sec">{user.role === 'asesor' ? 'Mi cartera' : `Cartera · ${user.branch ?? user.sede}`}</span>
          <h1>Clientes de la cartera</h1>
          <p className="small">
            Muestra sintética de la Sede Institucional (la cartera real supera S/ 100 millones). Estos filtros solo
            aplican a clientes registrados en la cartera, no a las zonas de captación.
          </p>
        </div>
        {loading ? <LoadingState compact label="Cargando resumen…" /> : data && (
          <div className="stat-row data-enter">
            <Stat label="Clientes" value={String(data.summary.clients)} />
            <Stat label="Saldo" value={formatSoles(data.summary.balance)} />
            <Stat label="Vencido + judicial" value={formatPct(data.summary.overdue_ratio)} warn={data.summary.overdue_ratio > 0.08} />
          </div>
        )}
      </section>

      <section className="card panel filters-bar" aria-label="Filtros de cartera">
        <div className="between">
          <span className="sec">Filtros de cartera {active ? `· ${active}` : ''}</span>
          <div className="row">
            {active > 0 && (
              <button className="text-btn" onClick={() => { setLoading(true); setFilters(EMPTY); setDateKind('') }}>
                Limpiar
              </button>
            )}
            <button className="btn ghost" onClick={exportCsv} disabled={!data?.clients.length}>
              Descargar CSV
            </button>
          </div>
        </div>
        <div className="filters-bar-fields">
          <label className="field search-field">
            <span className="label">Buscar</span>
            <input
              className="search"
              placeholder="Nombre, DNI u op."
              value={filters.q ?? ''}
              onChange={(e) => set({ q: e.target.value })}
            />
          </label>
          <div className="field">
            <span className="label">Estado contable</span>
            <MultiSelect
              label="Estado contable"
              values={filters.status ?? []}
              options={STATUSES.map((s) => ({
                value: s,
                label: STATUS_LABELS[s],
                hint: data?.summary.by_status[s] ? String(data.summary.by_status[s]) : undefined,
              }))}
              onChange={(v) => set({ status: v as AccountingStatus[] })}
            />
          </div>
          <div className="field">
            <span className="label">Producto</span>
            <MultiSelect
              label="Producto"
              width={320}
              values={filters.product ?? []}
              options={PRODUCT_GROUPS.flatMap((g) => g.products.map((p) => ({ value: p, label: p, group: g.label })))}
              onChange={(v) => set({ product: v })}
            />
          </div>
          <Range label="Días de atraso" min={filters.dpd_min} max={filters.dpd_max} onChange={(min, max) => set({ dpd_min: min, dpd_max: max })} />
          <Range label="Cuotas pagadas" min={filters.paid_min} max={filters.paid_max} onChange={(min, max) => set({ paid_min: min, paid_max: max })} />
          <div className="field portfolio-date-kind">
            <span className="label">Tipo de fecha</span>
            <Combobox label="Tipo de fecha" portal width={200} value={dateKind}
              onChange={(value) => changeDateKind(value as DateKind | '')}
              options={[{ value: '', label: 'Elegir tipo' }, ...DATE_KINDS]} />
          </div>
          {user.role !== 'asesor' && (
            <div className="field portfolio-advisor">
              <span className="label">Asesor</span>
              <Combobox label="Asesor" searchable portal value={String(filters.advisor_id ?? '')}
                onChange={(v) => set({ advisor_id: v ? Number(v) : null })}
                options={[{ value: '', label: 'Todos' }, ...advisors.map(([id, name]) => ({ value: String(id), label: name }))]} />
            </div>
          )}
        </div>
        {dateKind && <DateRange kind={dateKind} filters={filters} set={set} />}
      </section>

      <section className={`card panel table-panel wide ${!loading ? 'data-loaded' : ''}`} aria-busy={loading}>
        {error && <p className="error">{error}</p>}
        <div className="table-wrap">
          <table className="ztable">
            <thead>
              <tr>
                {['Cliente', 'Operación', 'Producto', 'Estado', 'Saldo', 'Cuota', 'Atraso', 'Cuotas', 'Desembolso', 'Cancelación', 'Asesor'].map((h, i) => (
                  <th key={h} className={i >= 4 && i <= 7 ? 'n' : undefined}>
                    <span className="th">{h}</span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {loading && <tr className="static"><td colSpan={11}><LoadingState label="Cargando cartera…" /></td></tr>}
              {!loading && (data?.clients ?? []).map((c) => (
                <ClientRow key={c.operation} c={c} onOpen={() => setOpen(c.operation)} />
              ))}
              {!loading && data && data.clients.length === 0 && (
                <tr className="static">
                  <td colSpan={11} className="small">
                    Ningún cliente cumple estos filtros.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
      <ModalPresence open={Boolean(open)}>
        {open && (
          <PersonModal
            target={{ kind: 'client', operation: open }}
            onClose={() => setOpen(null)}
            onRecorded={() => { setLoading(true); setVersion((v) => v + 1) }}
          />
        )}
      </ModalPresence>
    </div>
  )
}

function ClientRow({ c, onOpen }: { c: PortfolioRow; onOpen: () => void }) {
  return (
    <tr tabIndex={0} onClick={onOpen} onKeyDown={(e) => e.key === 'Enter' && onOpen()}>
      <td>
        <b>{c.full_name}</b>
        <div className="zd small mono">DNI {c.dni}</div>
      </td>
      <td className="mono">{c.operation}</td>
      <td>{c.product}</td>
      <td>
        <span className={`level ${STATUS_CLASS[c.accounting_status]}`}>{STATUS_LABELS[c.accounting_status]}</span>
      </td>
      <td className="n">{formatSoles(c.balance)}</td>
      <td className="n">{formatSoles(c.installment_amount)}</td>
      <td className="n">{c.days_past_due}</td>
      <td className="n">
        {c.installments_paid}/{c.term_installments}
      </td>
      <td>{formatDate(c.disbursed_on)}</td>
      <td>{formatDate(c.cancelled_on)}</td>
      <td>{c.advisor_name?.split(' ').slice(0, 2).join(' ')}</td>
    </tr>
  )
}

export function Stat({ label, value, warn }: { label: string; value: string; warn?: boolean }) {
  return (
    <div className={`stat ${warn ? 'warn' : ''}`}>
      <small>{label}</small>
      <b>{value}</b>
    </div>
  )
}

/** "5" → exactly 5; "1-3" → 1 to 3; "5-" → 5 or more; "-5" → up to 5. null when it can't be read. */
function parseRange(text: string): [number | null, number | null] | null {
  const t = text.replace(/\s+/g, '')
  if (!t) return [null, null]
  if (/^\d+$/.test(t)) return [Number(t), Number(t)]
  const m = /^(\d*)-(\d*)$/.exec(t)
  if (!m || (!m[1] && !m[2])) return null
  const a = m[1] ? Number(m[1]) : null
  const b = m[2] ? Number(m[2]) : null
  return a !== null && b !== null && a > b ? [b, a] : [a, b]
}

function rangeText(min?: number | null, max?: number | null): string {
  if (min == null && max == null) return ''
  if (min != null && min === max) return String(min)
  return `${min ?? ''}-${max ?? ''}`
}

function Range(props: {
  label: string
  min?: number | null
  max?: number | null
  onChange: (min: number | null, max: number | null) => void
}) {
  const [text, setText] = useState(() => rangeText(props.min, props.max))
  const invalid = parseRange(text) === null
  // "Limpiar" resets the filters: empty the box too.
  const cleared = props.min == null && props.max == null
  const [wasCleared, setWasCleared] = useState(cleared)
  if (cleared !== wasCleared) {
    setWasCleared(cleared)
    if (cleared && !parseRange(text)?.every((v) => v === null)) setText('')
  }
  return (
    <label className="field">
      <span className="label">{props.label}</span>
      <input
        className={`search range-input ${invalid ? 'invalid' : ''}`}
        inputMode="numeric"
        placeholder="5 o 1-3"
        title="Un número (5) o un intervalo (1-3). También 5- (5 o más) o -5 (hasta 5)."
        aria-invalid={invalid}
        value={text}
        onChange={(e) => {
          setText(e.target.value)
          const r = parseRange(e.target.value)
          if (r) props.onChange(r[0], r[1])
        }}
      />
    </label>
  )
}

type DateKind = 'disbursed' | 'cancelled'
const DATE_KINDS: { value: DateKind; label: string }[] = [
  { value: 'disbursed', label: 'Desembolso' },
  { value: 'cancelled', label: 'Cancelación' },
]

const datePatch = (kind: DateKind, from: string | null, to: string | null): Partial<PortfolioFilters> =>
  kind === 'disbursed' ? { disbursed_from: from, disbursed_to: to } : { cancelled_from: from, cancelled_to: to }

function DateRange({ kind, filters, set }: { kind: DateKind; filters: PortfolioFilters; set: (patch: Partial<PortfolioFilters>) => void }) {
  const from = filters[`${kind}_from`] ?? ''
  const to = filters[`${kind}_to`] ?? ''

  return (
    <div className="portfolio-date-range">
      <label className="field date-part">
        <span className="label">Desde</span>
        <input
          className="search"
          type="date"
          max={to || undefined}
          value={from}
          onChange={(e) => set(datePatch(kind, e.target.value || null, to || null))}
        />
      </label>
      <label className="field date-part">
        <span className="label">Hasta</span>
        <input
          className="search"
          type="date"
          min={from || undefined}
          value={to}
          onChange={(e) => set(datePatch(kind, from || null, e.target.value || null))}
        />
      </label>
    </div>
  )
}
