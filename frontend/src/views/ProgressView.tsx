import { useEffect, useState } from 'react'
import { api, type Activity, type DailyPoint, type Progress, type ProgressResponse } from '../api'
import { useSession } from '../session'
import { CHANNEL_LABELS, formatDateTime, formatPct, formatSoles, RESULT_LABELS } from './labels'
import { Stat } from './PortfolioView'

/** Advisor: own progress. Leader: per advisor and team. Zonal head: per branch. */
export function ProgressView() {
  const { user } = useSession()
  const [data, setData] = useState<ProgressResponse | null>(null)
  const [recent, setRecent] = useState<Activity[]>([])

  useEffect(() => {
    api.progress().then(setData)
    api.activities(15).then(setRecent)
  }, [])

  if (!data) return <p className="small page-loading">Cargando avance…</p>
  const t = data.total
  const title =
    user.role === 'asesor' ? 'Mi avance' : user.role === 'lider' ? `Avance del equipo · ${user.branch}` : `Avance por tienda · ${user.sede}`

  return (
    <div className="page-grid progress-page">
      <section className="page-head">
        <div>
          <span className="sec">{data.period} · metas del mes</span>
          <h1>{title}</h1>
          <p className="small">Gestiones y desembolsos frente a la meta. Incluye un historial sintético de dos semanas.</p>
        </div>
        <div className="stat-row">
          <Stat label="Avance" value={formatPct(t.pct)} />
          <Stat label="Gestiones" value={`${t.contacts} / ${t.target_contacts}`} />
          <Stat label="Desembolsos" value={`${t.disbursements} / ${t.target_disbursements}`} />
          <Stat label="Monto desembolsado" value={formatSoles(t.disbursed_amount)} />
        </div>
      </section>

      <section className="card panel">
        <span className="sec">Avance hacia la meta</span>
        <Goal label="Gestiones" value={t.contacts} target={t.target_contacts} />
        <Goal label="Créditos desembolsados" value={t.disbursements} target={t.target_disbursements} />
        <Goal label="Monto desembolsado" value={t.disbursed_amount} target={t.target_amount} money />
        {t.portfolio_clients > 0 && (
          <Goal label="Clientes de la cartera gestionados" value={t.portfolio_reached} target={t.portfolio_clients} />
        )}
        <span className="sec">Desembolsos acumulados</span>
        <Cumulative points={data.daily} target={t.target_amount} />
      </section>

      <section className="card panel table-panel">
        {user.role === 'jefe_zonal' && <ProgressTable title="Por tienda" rows={data.branches} />}
        {user.role !== 'asesor' && data.teams.length > 0 && <ProgressTable title="Por equipo" rows={data.teams} />}
        {user.role !== 'jefe_zonal' && <ProgressTable title={user.role === 'asesor' ? 'Detalle' : 'Por asesor'} rows={data.advisors} />}
        <span className="sec">Últimas gestiones</span>
        <ul className="history">
          {recent.map((a) => (
            <li key={a.id}>
              <span className="mono small">{formatDateTime(a.at)}</span>
              <b>{RESULT_LABELS[a.result]}</b>
              <span className="small">
                {a.person_name} · {CHANNEL_LABELS[a.channel]}
                {user.role !== 'asesor' ? ` · ${a.advisor_name}` : ''}
                {a.amount ? ` · ${formatSoles(a.amount)}` : ''}
              </span>
            </li>
          ))}
        </ul>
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

function ProgressTable({ title, rows }: { title: string; rows: Progress[] }) {
  return (
    <>
      <span className="sec">{title}</span>
      <div className="table-wrap">
        <table className="ztable">
          <thead>
            <tr>
              {['', 'Avance', 'Gestiones', 'Efectivas', 'Solicitudes', 'Desembolsos', 'Monto'].map((h, i) => (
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

/** Cumulative disbursed amount per day, against the monthly target. */
function Cumulative({ points, target }: { points: DailyPoint[]; target: number }) {
  if (!points.length) return <p className="small">Sin gestiones en el periodo.</p>
  const w = 520
  const h = 150
  const cum = points.reduce<number[]>((acc, p) => [...acc, (acc.at(-1) ?? 0) + p.disbursed_amount], [])
  const sum = cum.at(-1) ?? 0
  const top = Math.max(target, sum) || 1
  const x = (i: number) => (points.length === 1 ? w / 2 : (i / (points.length - 1)) * (w - 20) + 10)
  const y = (v: number) => h - 18 - (v / top) * (h - 30)
  const line = cum.map((v, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(' ')
  return (
    <svg className="cum-chart" viewBox={`0 0 ${w} ${h}`} role="img" aria-label={`Desembolsado acumulado: ${formatSoles(sum)}`}>
      <line x1={10} x2={w - 10} y1={y(target)} y2={y(target)} className="target" />
      <text x={w - 10} y={y(target) - 4} textAnchor="end" className="lbl">
        meta {formatSoles(target)}
      </text>
      <path d={line} className="cum" />
      {cum.map((v, i) => (
        <circle key={i} cx={x(i)} cy={y(v)} r={2.5} className="dot" />
      ))}
      <text x={10} y={h - 4} className="lbl">
        {points[0].day.slice(5)}
      </text>
      <text x={w - 10} y={h - 4} textAnchor="end" className="lbl">
        {points[points.length - 1].day.slice(5)} · {formatSoles(sum)}
      </text>
    </svg>
  )
}
