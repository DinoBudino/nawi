import { useEffect, useState } from 'react'
import { api, type AssignmentsResponse } from '../api'
import { useSession } from '../session'
import { formatDate } from './labels'
import { Stat } from './PortfolioView'

/** Zones handed out per branch. The leader can remove them (new ones are assigned from the map). */
export function AssignmentsView({ version, onChanged }: { version: number; onChanged: () => void }) {
  const { user } = useSession()
  const [data, setData] = useState<AssignmentsResponse | null>(null)
  const [local, setLocal] = useState(0)

  useEffect(() => {
    api.assignments().then(setData)
  }, [version, local])

  const remove = (id: number) =>
    api.unassign(id).then(() => {
      setLocal((v) => v + 1)
      onChanged()
    })

  const branches = [...new Set((data?.assignments ?? []).map((a) => a.branch))].sort()
  return (
    <div className="page-grid">
      <section className="page-head">
        <div>
          <span className="sec">Asignaciones de zonas</span>
          <h1>{user.role === 'lider' ? `Zonas de ${user.branch}` : `Zonas asignadas · ${user.sede}`}</h1>
          <p className="small">
            {user.role === 'lider'
              ? 'Para asignar una zona nueva, ábrela en el mapa y usa «Asignar zona a mi equipo».'
              : 'Lo que cada líder entregó a sus equipos y asesores.'}
          </p>
        </div>
        {data && (
          <div className="stat-row">
            <Stat label="Zonas asignadas" value={String(data.assignments.length)} />
            <Stat label="Potenciales en ellas" value={String(data.assignments.reduce((s, a) => s + a.prospects, 0))} />
          </div>
        )}
      </section>
      <section className="card panel table-panel wide">
        {branches.map((b) => (
          <div key={b}>
            <span className="sec">{b}</span>
            <div className="table-wrap">
              <table className="ztable">
                <thead>
                  <tr>
                    {['Zona', 'Asignada a', 'Potenciales', 'Desde', ''].map((h, i) => (
                      <th key={i} className={i === 2 ? 'n' : undefined}>
                        <span className="th">{h}</span>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {data!.assignments
                    .filter((a) => a.branch === b)
                    .map((a) => (
                      <tr key={a.id} className="static">
                        <td>
                          <b>{a.zone_name ?? a.h3}</b>
                        </td>
                        <td>{a.team_name ? `${a.team_name} (equipo)` : a.advisor_name}</td>
                        <td className="n">{a.prospects}</td>
                        <td>{formatDate(a.assigned_at)}</td>
                        <td>
                          {user.role === 'lider' && (
                            <button className="text-btn" onClick={() => void remove(a.id)}>
                              Quitar
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          </div>
        ))}
        {data && data.teams.length > 0 && (
          <>
            <span className="sec">Equipos</span>
            <ul className="teams">
              {data.teams.map((t) => (
                <li key={t.id}>
                  <b>
                    {t.name} · {t.branch}
                  </b>
                  <span className="small">{t.members.map((m) => m.full_name).join(' · ')}</span>
                </li>
              ))}
            </ul>
          </>
        )}
      </section>
    </div>
  )
}
