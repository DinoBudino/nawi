import { useEffect, useMemo, useState } from 'react'
import { api, type AccountingStatus, type PortfolioFilters, type PortfolioResponse, type PortfolioRow } from '../api'
import { downloadText } from '../format'
import { useSession } from '../session'
import { csvRow, formatDate, formatPct, formatSoles, STATUS_CLASS, STATUS_LABELS } from './labels'
import { PersonModal } from './PersonModal'

const STATUSES = Object.keys(STATUS_LABELS) as AccountingStatus[]
const EMPTY: PortfolioFilters = {}

/** Clients of the (synthetic) portfolio, with filters that apply only to them. */
export function PortfolioView() {
  const { user } = useSession()
  const [filters, setFilters] = useState<PortfolioFilters>(EMPTY)
  const [data, setData] = useState<PortfolioResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [open, setOpen] = useState<string | null>(null)
  const [version, setVersion] = useState(0)

  useEffect(() => {
    const timer = window.setTimeout(() => {
      api
        .portfolio(filters)
        .then((r) => {
          setData(r)
          setError(null)
        })
        .catch(() => setError('No se pudo cargar la cartera'))
    }, 250)
    return () => window.clearTimeout(timer)
  }, [filters, version])

  const set = (patch: Partial<PortfolioFilters>) => setFilters((f) => ({ ...f, ...patch }))
  const num = (v: string) => (v === '' ? null : Math.max(0, Number(v)))
  const toggleStatus = (s: AccountingStatus) => {
    const now = new Set(filters.status ?? [])
    if (now.has(s)) now.delete(s)
    else now.add(s)
    set({ status: [...now] })
  }
  const active = Object.values(filters).filter((v) => v !== null && v !== undefined && v !== '' && !(Array.isArray(v) && !v.length)).length

  const advisors = useMemo(() => {
    const seen = new Map<number, string>()
    for (const c of data?.clients ?? []) if (c.advisor_id) seen.set(c.advisor_id, c.advisor_name ?? '')
    return [...seen.entries()].sort((a, b) => a[1].localeCompare(b[1]))
  }, [data])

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
        {data && (
          <div className="stat-row">
            <Stat label="Clientes" value={String(data.summary.clients)} />
            <Stat label="Saldo" value={formatSoles(data.summary.balance)} />
            <Stat label="Vencido + judicial" value={formatPct(data.summary.overdue_ratio)} warn={data.summary.overdue_ratio > 0.08} />
          </div>
        )}
      </section>

      <section className="card panel filters-panel" aria-label="Filtros de cartera">
        <div className="between">
          <span className="sec">Filtros de cartera {active ? `· ${active}` : ''}</span>
          {active > 0 && (
            <button className="text-btn" onClick={() => setFilters(EMPTY)}>
              Limpiar
            </button>
          )}
        </div>
        <input
          className="search"
          placeholder="Buscar por nombre, DNI u operación"
          value={filters.q ?? ''}
          onChange={(e) => set({ q: e.target.value })}
        />
        <div className="field">
          <span className="label">Estado contable</span>
          <div className="chips">
            {STATUSES.map((s) => (
              <button key={s} className={`chip ${filters.status?.includes(s) ? 'on' : ''}`} onClick={() => toggleStatus(s)}>
                {STATUS_LABELS[s]}
                {data?.summary.by_status[s] ? ` · ${data.summary.by_status[s]}` : ''}
              </button>
            ))}
          </div>
        </div>
        <Range label="Días de atraso" min={filters.dpd_min} max={filters.dpd_max} onMin={(v) => set({ dpd_min: num(v) })} onMax={(v) => set({ dpd_max: num(v) })} />
        <Range label="Cuotas pagadas" min={filters.paid_min} max={filters.paid_max} onMin={(v) => set({ paid_min: num(v) })} onMax={(v) => set({ paid_max: num(v) })} />
        <Dates label="Fecha de desembolso" from={filters.disbursed_from} to={filters.disbursed_to} onFrom={(v) => set({ disbursed_from: v || null })} onTo={(v) => set({ disbursed_to: v || null })} />
        <Dates label="Fecha de cancelación" from={filters.cancelled_from} to={filters.cancelled_to} onFrom={(v) => set({ cancelled_from: v || null })} onTo={(v) => set({ cancelled_to: v || null })} />
        {user.role !== 'asesor' && (
          <label className="field">
            <span className="label">Asesor</span>
            <select
              className="select"
              value={filters.advisor_id ?? ''}
              onChange={(e) => set({ advisor_id: e.target.value ? Number(e.target.value) : null })}
            >
              <option value="">Todos</option>
              {advisors.map(([id, name]) => (
                <option key={id} value={id}>
                  {name}
                </option>
              ))}
            </select>
          </label>
        )}
        <button className="btn ghost" onClick={exportCsv} disabled={!data?.clients.length}>
          Descargar CSV
        </button>
      </section>

      <section className="card panel table-panel">
        {error && <p className="error">{error}</p>}
        <div className="table-wrap">
          <table className="ztable">
            <thead>
              <tr>
                {['Cliente', 'Operación', 'Estado', 'Saldo', 'Cuota', 'Atraso', 'Cuotas', 'Desembolso', 'Cancelación', 'Asesor'].map((h, i) => (
                  <th key={h} className={i >= 3 && i <= 6 ? 'n' : undefined}>
                    <span className="th">{h}</span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {(data?.clients ?? []).map((c) => (
                <ClientRow key={c.operation} c={c} onOpen={() => setOpen(c.operation)} />
              ))}
              {data && data.clients.length === 0 && (
                <tr className="static">
                  <td colSpan={10} className="small">
                    Ningún cliente cumple estos filtros.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
      {open && (
        <PersonModal
          target={{ kind: 'client', operation: open }}
          onClose={() => setOpen(null)}
          onRecorded={() => setVersion((v) => v + 1)}
        />
      )}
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

function Range(props: { label: string; min?: number | null; max?: number | null; onMin: (v: string) => void; onMax: (v: string) => void }) {
  return (
    <div className="field">
      <span className="label">{props.label}</span>
      <div className="row">
        <input className="search grow" type="number" min={0} placeholder="desde" value={props.min ?? ''} onChange={(e) => props.onMin(e.target.value)} />
        <input className="search grow" type="number" min={0} placeholder="hasta" value={props.max ?? ''} onChange={(e) => props.onMax(e.target.value)} />
      </div>
    </div>
  )
}

function Dates(props: { label: string; from?: string | null; to?: string | null; onFrom: (v: string) => void; onTo: (v: string) => void }) {
  return (
    <div className="field">
      <span className="label">{props.label}</span>
      <div className="row">
        <input className="search grow" type="date" aria-label={`${props.label} desde`} value={props.from ?? ''} onChange={(e) => props.onFrom(e.target.value)} />
        <input className="search grow" type="date" aria-label={`${props.label} hasta`} value={props.to ?? ''} onChange={(e) => props.onTo(e.target.value)} />
      </div>
    </div>
  )
}
