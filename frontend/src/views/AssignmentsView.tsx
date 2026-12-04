import { useEffect, useState } from 'react'
import { normalize } from '../text'
import { api, type Assignment, type AssignmentsResponse, type Team, type TeamInput } from '../api'
import { useSession } from '../session'
import { Modal } from './Modal'
import { ModalPresence } from './ModalPresence'
import { AssignModal } from './AssignModal'
import { Combobox } from '../components/filters/Combobox'
import { InfoIcon, PersonAddIcon, TeamIcon, TrashIcon } from '../components/icons'
import { formatDate } from './labels'
import { LoadingState } from './LoadingState'

export function AssignmentsView({ version, onChanged }: { version: number; onChanged: () => void }) {
  const { user } = useSession()
  const [data, setData] = useState<AssignmentsResponse | null>(null)
  const [loadedVersion, setLoadedVersion] = useState(-1)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [team, setTeam] = useState<{ id: number | null; value: TeamInput } | null>(null)
  const [assignment, setAssignment] = useState<Assignment | null>(null)
  const [busy, setBusy] = useState(false)
  const leader = user.role === 'lider'
  const loading = loadedVersion !== version
  const query = normalize(search.trim())
  const teams = (data?.teams ?? []).filter((t) => !query || normalize([
    t.name,
    ...t.memberships.map((m) => t.members.find((u) => u.id === m.user_id)?.full_name ?? ''),
  ].join(' ')).includes(query))
  const assignments = (data?.assignments ?? []).filter((a) => !query || normalize([
    a.zone_name ?? a.h3, a.h3, a.team_name ?? '', a.advisor_name ?? '',
  ].join(' ')).includes(query))
  useEffect(() => {
    let current = true
    api.assignments()
      .then((response) => { if (current) { setData(response); setError('') } })
      .catch((e: Error) => { if (current) setError(e.message) })
      .finally(() => { if (current) setLoadedVersion(version) })
    return () => { current = false }
  }, [version])
  const edit = (t?: Team) => { setError(''); setTeam({ id: t?.id ?? null, value: t ? { name: t.name, memberships: t.memberships } : { name: '', memberships: [] } }) }
  const run = async (action: () => Promise<unknown>) => {
    setBusy(true); setError('')
    try { await action(); setTeam(null); setAssignment(null); onChanged() }
    catch (e) { setError(e instanceof Error ? e.message : 'No se pudo guardar') }
    finally { setBusy(false) }
  }
  return <div className="page-grid">
    <section className="page-head"><div><h1>{leader ? 'Gestión de asesores' : 'Asignaciones de zonas'}</h1>
      <p className="small">Equipos y planificación por períodos · {user.branch ?? user.sede}</p></div>
      {leader && <button className="btn primary" onClick={() => edit()}><TeamIcon size={17} />Crear equipo</button>}
    </section>
    {error && !team && <p className="error assignments-error" role="alert">{error}</p>}
    <section className="card panel filters-bar assignments-filters" aria-label="Filtros de equipos y zonas">
      <span className="sec">Filtros</span>
      <div className="filters-bar-fields">
        <label className="field search-field">
          <span className="label">Buscar equipos o zonas</span>
          <input className="search" type="search" placeholder="Equipo, asesor o zona" value={search} onChange={(e) => setSearch(e.target.value)} />
        </label>
        {search && <button type="button" className="text-btn" onClick={() => setSearch('')}>Limpiar</button>}
      </div>
    </section>
    <section className={`card panel teams-panel ${!loading ? 'data-loaded' : ''}`} aria-busy={loading}>
      <h2 className="panel-heading">Equipos<InfoTip id="teams-help" label="Información sobre equipos" text="Un asesor puede cambiar de equipo en otro período; los días Desde y Hasta están incluidos." /></h2>
      {loading && <LoadingState label="Cargando equipos…" />}
      {!loading && teams.map((t) => <div className="block" key={t.id}>
        <div className="between"><h3>{t.name}</h3>{leader && <button className="btn ghost" onClick={() => edit(t)}>Editar equipo</button>}</div>
        <ul>{t.memberships.map((m) => <li key={`${m.user_id}-${m.starts_on}`}>
          {t.members.find((u) => u.id === m.user_id)?.full_name} · {formatDate(m.starts_on)} — {formatDate(m.ends_on)}
        </li>)}</ul>
      </div>)}
      {!loading && data && teams.length === 0 && <p>{query ? 'No hay equipos que coincidan con la búsqueda.' : 'No hay equipos. Crea uno para planificar.'}</p>}
    </section>
    <section className={`card panel table-panel assignments-table-panel ${!loading ? 'data-loaded' : ''}`} aria-busy={loading}>
      <h2 className="panel-heading">Planificación de zonas<InfoTip id="planning-help" label="Información sobre planificación de zonas" text="Selecciona una zona del mapa para crear una asignación." /></h2>
      <div className="table-wrap">
        <table className="ztable">
          <thead>
            <tr>
              {['Zona', 'Equipo / asesor', 'Desde', 'Hasta'].map((h) => (
                <th key={h}><span className="th">{h}</span></th>
              ))}
            </tr>
          </thead>
          <tbody>
            {loading && <tr className="static"><td colSpan={4}><LoadingState label="Cargando asignaciones…" /></td></tr>}
            {!loading && assignments.map((a) => (
              <tr className={leader ? undefined : 'static'} key={a.id} tabIndex={leader ? 0 : undefined}
                onClick={leader ? () => setAssignment(a) : undefined}
                onKeyDown={leader ? (e) => { if (e.key === 'Enter') setAssignment(a) } : undefined}>
                <td><b>{a.zone_name ?? a.h3}</b></td>
                <td>{a.team_name ?? a.advisor_name}</td>
                <td>{formatDate(a.starts_on)}</td>
                <td>{formatDate(a.ends_on)}</td>
              </tr>
            ))}
            {!loading && data && assignments.length === 0 && (
              <tr className="static"><td colSpan={4} className="small">{query ? 'No hay zonas que coincidan con la búsqueda.' : 'No hay zonas planificadas todavía.'}</td></tr>
            )}
          </tbody>
        </table>
      </div>
    </section>
    <ModalPresence open={Boolean(team)}>
    {team && <Modal wide title={team.id ? 'Editar equipo' : 'Crear equipo'} onClose={() => setTeam(null)}>
      <form className="team-form" onSubmit={(e) => { e.preventDefault(); void run(() => api.saveTeam(team.id, team.value)) }}>
        <fieldset disabled={busy}>
          <label className="field">Nombre del equipo<input className="input" required minLength={2} maxLength={80} value={team.value.name} onChange={(e) => setTeam({ ...team, value: { ...team.value, name: e.target.value } })} /></label>
          {team.value.memberships.map((m, i) => {
            const change = (patch: Partial<typeof m>) => setTeam({ ...team, value: { ...team.value, memberships: team.value.memberships.map((x, j) => i === j ? { ...x, ...patch } : x) } })
            return <div className="team-member" key={i}>
              <div className="team-fields">
                <div className="field team-choice">
                  <span className="label">Asesor</span>
                  <Combobox label="Asesor" searchable portal value={String(m.user_id || '')} onChange={(v) => change({ user_id: Number(v) })}
                    options={(data?.advisors ?? []).map((u) => ({ value: String(u.id), label: u.full_name }))} />
                </div>
                <label className="field">Desde<input className="input" type="date" required value={m.starts_on} max={m.ends_on || undefined} onChange={(e) => change({ starts_on: e.target.value })} /></label>
                <label className="field">Hasta<input className="input" type="date" required value={m.ends_on} min={m.starts_on || undefined} onChange={(e) => change({ ends_on: e.target.value })} /></label>
              </div>
              <div className="team-member-actions">
                <button type="button" className="btn danger" onClick={() => setTeam({ ...team, value: { ...team.value, memberships: team.value.memberships.filter((_, j) => i !== j) } })}><TrashIcon size={17} />Quitar miembro</button>
              </div>
            </div>
          })}
          {error && <p className="error" role="alert">{error}</p>}
          <div className="team-form-actions">
            <button type="button" className="btn ghost" onClick={() => setTeam({ ...team, value: { ...team.value, memberships: [...team.value.memberships, { user_id: 0, starts_on: '', ends_on: '' }] } })}><PersonAddIcon size={17} />Agregar asesor / período</button>
            <button className="btn primary" type="submit" disabled={team.value.memberships.some((m) => !m.user_id)}>Guardar equipo</button>
          </div>
        </fieldset>
      </form>
    </Modal>}
    </ModalPresence>
    <ModalPresence open={Boolean(assignment)}>
      {assignment && <AssignModal h3={assignment.h3} assignment={assignment} onClose={() => setAssignment(null)} onAssigned={() => { setAssignment(null); onChanged() }} />}
    </ModalPresence>
  </div>
}

function InfoTip({ id, label, text }: { id: string; label: string; text: string }) {
  return <span className="info-tip">
    <button type="button" className="info-tip-button" aria-label={label} aria-describedby={id}><InfoIcon size={17} /></button>
    <span className="info-tip-text" id={id} role="tooltip">{text}</span>
  </span>
}
