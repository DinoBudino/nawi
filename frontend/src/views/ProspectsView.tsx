import { useEffect, useState } from 'react'
import { api, type Prospect, type ProspectsResponse } from '../api'
import { downloadText } from '../format'
import { useSession } from '../session'
import { csvRow, formatSoles, RATING_CLASS, RESULT_LABELS } from './labels'
import { PersonModal } from './PersonModal'
import { ModalPresence } from './ModalPresence'
import { LoadingState } from './LoadingState'
import { Stat } from './PortfolioView'

const PAGE = 100

/** People in the synthetic RCC who are not clients and have a good rating, in the user's zones. */
export function ProspectsView() {
  const { user } = useSession()
  const [zone, setZone] = useState<string | null>(null)
  const [data, setData] = useState<ProspectsResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [loadingMore, setLoadingMore] = useState(false)
  const [error, setError] = useState('')
  const [rows, setRows] = useState<Prospect[]>([])
  const [open, setOpen] = useState<string | null>(null)
  const [version, setVersion] = useState(0)

  useEffect(() => {
    let current = true
    api.prospects({ h3: zone, limit: PAGE })
      .then((r) => {
        if (!current) return
        setData(r)
        setRows(r.prospects)
        setError('')
      })
      .catch(() => { if (current) setError('No se pudieron cargar los potenciales') })
      .finally(() => { if (current) setLoading(false) })
    return () => { current = false }
  }, [zone, version])

  const more = async () => {
    setLoadingMore(true)
    try {
      const next = await api.prospects({ h3: zone, limit: PAGE, offset: rows.length })
      setRows((prev) => [...prev, ...next.prospects])
    } catch { setError('No se pudieron cargar más potenciales') }
    finally { setLoadingMore(false) }
  }
  const chooseZone = (next: string | null) => {
    if (next === zone) return
    setLoading(true)
    setZone(next)
  }

  const exportCsv = async () => {
    const all = await api.prospects({ h3: zone, limit: 500 })
    const head = ['Nombre', 'DNI', 'Teléfono', 'Zona', 'Entidades', 'Deuda total', 'Peor calificación', 'Última gestión']
    const lines = all.prospects.map((p) =>
      csvRow([p.full_name, p.dni, p.phone, p.zone_name, p.lenders, p.total_debt, p.worst_rating, p.last_result]),
    )
    downloadText('nawi-potenciales-rcc-sintetico.csv', ['# RCC sintético: personas inventadas', csvRow(head), ...lines].join('\n'))
  }

  const scope =
    user.role === 'asesor' ? 'en tus zonas asignadas' : user.role === 'lider' ? `cerca de ${user.branch}` : `en la ${user.sede}`
  const top = data?.by_zone.slice(0, 12) ?? []
  const maxCount = top[0]?.count ?? 1

  return (
    <div className="page-grid">
      <section className="page-head">
        <div>
          <span className="sec">Potenciales clientes · RCC sintético</span>
          <h1>Personas con crédito en otras entidades {scope}</h1>
          <p className="small">
            Se cruza el RCC con la cartera por DNI: aparecen quienes no son clientes de la Caja y tienen calificación
            Normal o CPP. Datos inventados para el piloto.
          </p>
        </div>
        {loading ? <LoadingState compact label="Cargando resumen…" /> : data && (
          <div className="stat-row data-enter">
            <Stat label="Potenciales" value={String(data.total)} />
            <Stat label="Zonas" value={String(data.by_zone.length)} />
          </div>
        )}
      </section>

      <section className={`card panel filters-panel ${!loading ? 'data-loaded' : ''}`}>
        <span className="sec">Zonas con más potenciales</span>
        {loading && <LoadingState compact label="Cargando zonas…" />}
        <ul className="bars">
          <li>
            <button className={`bar-row ${zone === null ? 'on' : ''}`} onClick={() => chooseZone(null)}>
              <span>Todas</span>
              <b>{data?.total ?? '…'}</b>
            </button>
          </li>
          {top.map((z) => (
            <li key={z.h3}>
              <button className={`bar-row ${zone === z.h3 ? 'on' : ''}`} onClick={() => chooseZone(z.h3)}>
                <span>{z.zone_name ?? z.h3}</span>
                <b>{z.count}</b>
                <i style={{ width: `${(100 * z.count) / maxCount}%` }} />
              </button>
            </li>
          ))}
        </ul>
        <button className="btn ghost" onClick={() => void exportCsv()} disabled={loading || !data?.total}>
          Descargar CSV
        </button>
      </section>

      <section className={`card panel table-panel ${!loading ? 'data-loaded' : ''}`} aria-busy={loading || loadingMore}>
        {error && <p className="error" role="alert">{error}</p>}
        <div className="table-wrap">
          <table className="ztable">
            <thead>
              <tr>
                {['Persona', 'Zona', 'Entidades', 'Deuda total', 'Calificación', 'Última gestión'].map((h, i) => (
                  <th key={h} className={i === 2 || i === 3 ? 'n' : undefined}>
                    <span className="th">{h}</span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {loading && <tr className="static"><td colSpan={6}><LoadingState label="Cargando potenciales…" /></td></tr>}
              {!loading && rows.map((p) => (
                <tr key={p.dni} tabIndex={0} onClick={() => setOpen(p.dni)} onKeyDown={(e) => e.key === 'Enter' && setOpen(p.dni)}>
                  <td>
                    <b>{p.full_name}</b>
                    <div className="zd small mono">DNI {p.dni}</div>
                  </td>
                  <td>{p.zone_name}</td>
                  <td className="n">{p.lenders}</td>
                  <td className="n">{formatSoles(p.total_debt)}</td>
                  <td>
                    <span className={`level ${RATING_CLASS[p.worst_rating] ?? ''}`}>{p.worst_rating}</span>
                  </td>
                  <td>{p.last_result ? RESULT_LABELS[p.last_result] : <span className="small">Sin gestión</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!loading && data && rows.length < data.total && (
          <button className="btn ghost" onClick={() => void more()} disabled={loadingMore}>
            {loadingMore && <span className="loading-spinner" aria-hidden="true" />}
            {loadingMore ? 'Cargando…' : `Ver más (${rows.length} de ${data.total})`}
          </button>
        )}
      </section>
      <ModalPresence open={Boolean(open)}>
        {open && <PersonModal target={{ kind: 'prospect', dni: open }} onClose={() => setOpen(null)} onRecorded={() => { setLoading(true); setVersion((v) => v + 1) }} />}
      </ModalPresence>
    </div>
  )
}
