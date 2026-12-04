import { useEffect, useRef, useState } from 'react'
import { normalize } from '../text'
import { api, type Assignment, type AssignmentsResponse, type Team, type TeamInput } from '../api'
import { useSession } from '../session'
import { Modal } from './Modal'
import { ModalPresence } from './ModalPresence'
import { AssignModal } from './AssignModal'
import { Combobox } from '../components/filters/Combobox'
import { CalendarIcon, InfoIcon, PencilIcon, PersonAddIcon, PersonIcon, TeamIcon, TrashIcon } from '../components/icons'
import { formatDate } from './labels'
import { LoadingState } from './LoadingState'

type TeamMemberDraft = TeamInput['memberships'][number] & { uiId: number; removing?: boolean }
type TeamDraft = { id: number | null; value: { name: string; memberships: TeamMemberDraft[] } }
const MEMBER_EXIT_MS = 180

export function AssignmentsView({ version, onChanged }: { version: number; onChanged: () => void }) {
  const { user } = useSession()
  const [data, setData] = useState<AssignmentsResponse | null>(null)
  const [loadedVersion, setLoadedVersion] = useState(-1)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [team, setTeam] = useState<TeamDraft | null>(null)
  const nextMemberId = useRef(0)
  const [assignment, setAssignment] = useState<Assignment | null>(null)
  const [busy, setBusy] = useState(false)
  const leader = user.role === 'lider'
  const loading = loadedVersion !== version
  const query = normalize(search.trim())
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
  const edit = (t?: Team) => { setError(''); setTeam({ id: t?.id ?? null, value: { name: t?.name ?? '', memberships: (t?.memberships ?? []).map((m) => ({ ...m, uiId: ++nextMemberId.current })) } }) }
  const removeMember = (uiId: number) => {
    setTeam((current) => current && { ...current, value: { ...current.value, memberships: current.value.memberships.map((m) => m.uiId === uiId ? { ...m, removing: true } : m) } })
    window.setTimeout(() => {
      setTeam((current) => current && { ...current, value: { ...current.value, memberships: current.value.memberships.filter((m) => m.uiId !== uiId) } })
    }, MEMBER_EXIT_MS)
  }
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
    <section className={`card panel teams-panel ${!loading ? 'data-loaded' : ''}`} aria-busy={loading}>
      <h2 className="panel-heading">Equipos<InfoTip id="teams-help" label="Información sobre equipos" text="Un asesor puede cambiar de equipo en otro período; los días Desde y Hasta están incluidos." /></h2>
      {loading && <LoadingState label="Cargando equipos…" />}
      {!loading && (data?.teams ?? []).map((t) => <article className="team-summary" key={t.id}>
        <div className="team-summary-header">
          <div className="team-summary-name">
            <span className="team-summary-icon"><TeamIcon size={20} /></span>
            <div><span className="sec">Equipo</span><h3>{t.name}</h3></div>
          </div>
          {leader && <button className="btn ghost square team-summary-edit" aria-label={`Editar equipo ${t.name}`} title={`Editar equipo ${t.name}`} onClick={() => edit(t)}><PencilIcon size={17} /></button>}
        </div>
        <div className="team-summary-members">
          <span className="sec">Integrantes</span>
          <div className="team-summary-member-list">
            {t.memberships.map((m) => <div className="team-summary-member" key={`${m.user_id}-${m.starts_on}`}>
              <PersonIcon size={17} />
              <span>
                <b>{t.members.find((u) => u.id === m.user_id)?.full_name ?? 'Asesor'}</b>
                <small><CalendarIcon size={13} />{formatDate(m.starts_on)} — {formatDate(m.ends_on)}</small>
              </span>
            </div>)}
            {t.memberships.length === 0 && <span className="small">Sin asesores asignados.</span>}
          </div>
        </div>
      </article>)}
      {!loading && data?.teams.length === 0 && <p>No hay equipos. Crea uno para planificar.</p>}
    </section>
    <section className={`card panel table-panel assignments-table-panel ${!loading ? 'data-loaded' : ''}`} aria-busy={loading}>
      <h2 className="panel-heading">Planificación de zonas<InfoTip id="planning-help" label="Información sobre planificación de zonas" text="Selecciona una zona del mapa para crear una asignación." /></h2>
      <div className="assignments-filters" role="search" aria-label="Filtrar planificación de zonas">
        <span className="sec">Filtros</span>
        <div className="assignments-filter-controls">
          <label className="field">
            <span className="label">Buscar</span>
            <input className="search" type="search" placeholder="Zona, equipo o asesor" value={search} onChange={(e) => setSearch(e.target.value)} />
          </label>
          {search && <button type="button" className="text-btn" onClick={() => setSearch('')}>Limpiar</button>}
        </div>
      </div>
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
      <form className="team-form" onSubmit={(e) => { e.preventDefault(); void run(() => api.saveTeam(team.id, { name: team.value.name, memberships: team.value.memberships.map(({ user_id, starts_on, ends_on }) => ({ user_id, starts_on, ends_on })) })) }}>
        <fieldset disabled={busy}>
          <label className="field">Nombre del equipo<input className="input" required minLength={2} maxLength={80} value={team.value.name} onChange={(e) => setTeam({ ...team, value: { ...team.value, name: e.target.value } })} /></label>
          <div className="team-members-grid">{team.value.memberships.map((m, i) => {
            const change = (patch: Partial<typeof m>) => setTeam((current) => current && { ...current, value: { ...current.value, memberships: current.value.memberships.map((x) => x.uiId === m.uiId ? { ...x, ...patch } : x) } })
            return <div className={`team-member${m.removing ? ' is-leaving' : ''}`} key={m.uiId}>
              <span className="sec">Integrante {i + 1}</span>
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
                <button type="button" className="btn danger" disabled={m.removing} onClick={() => removeMember(m.uiId)}><TrashIcon size={17} />Quitar miembro</button>
              </div>
            </div>
          })}</div>
          {error && <p className="error" role="alert">{error}</p>}
          <div className="team-form-actions">
            <button type="button" className="btn ghost" onClick={() => setTeam((current) => current && { ...current, value: { ...current.value, memberships: [...current.value.memberships, { uiId: ++nextMemberId.current, user_id: 0, starts_on: '', ends_on: '' }] } })}><PersonAddIcon size={17} />Agregar asesor / período</button>
            <button className="btn primary" type="submit" disabled={team.value.memberships.some((m) => !m.user_id || m.removing)}>Guardar equipo</button>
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
