import { useEffect, useState } from 'react'
import { api, type Assignment, type AssignmentsResponse } from '../api'
import { Modal } from './Modal'
import { Combobox } from '../components/filters/Combobox'
import { TrashIcon } from '../components/icons'

export function AssignModal({ h3, zoneName, assignment, onClose, onAssigned }: {
  h3: string; zoneName?: string; assignment?: Assignment; onClose: () => void; onAssigned: () => void
}) {
  const [data, setData] = useState<AssignmentsResponse | null>(null)
  const [choice, setChoice] = useState(assignment ? (assignment.team_id ? `team:${assignment.team_id}` : `advisor:${assignment.advisor_id}`) : '')
  const [from, setFrom] = useState(assignment?.starts_on ?? '')
  const [to, setTo] = useState(assignment?.ends_on ?? '')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => { api.assignments().then(setData).catch((e: Error) => setError(e.message)) }, [])
  const submit = async () => {
    setBusy(true)
    setError('')
    const [kind, id] = choice.split(':')
    const body = { h3, team_id: kind === 'team' ? Number(id) : null, advisor_id: kind === 'advisor' ? Number(id) : null, starts_on: from, ends_on: to }
    try {
      if (assignment) await api.editAssignment(assignment.id, body)
      else await api.assign(body)
      onAssigned()
    } catch (e) { setError(e instanceof Error ? e.message : 'No se pudo guardar') }
    finally { setBusy(false) }
  }
  const remove = async () => {
    if (!assignment) return
    setBusy(true)
    setError('')
    try { await api.unassign(assignment.id); onAssigned() }
    catch (e) { setError(e instanceof Error ? e.message : 'No se pudo quitar la asignación') }
    finally { setBusy(false) }
  }
  return <Modal wide={Boolean(assignment)} title={assignment ? 'Editar planificación' : 'Planificar asignación'} onClose={onClose}>
    <p className="small"><b>{assignment?.zone_name ?? zoneName ?? 'Zona'}</b> · Los períodos incluyen ambos días. Se comprobarán los cruces antes de guardar.</p>
    <form className={`assign-form ${assignment ? '' : 'assign-new'}`} onSubmit={(e) => { e.preventDefault(); void submit() }}>
      <div className="assign-fields">
        <div className="field assign-choice">
          <span className="label">Equipo o asesor</span>
          <Combobox label="Equipo o asesor" searchable portal value={choice} onChange={setChoice} options={[
            ...(data?.teams ?? []).map((t) => ({ value: `team:${t.id}`, label: `Equipo · ${t.name}` })),
            ...(data?.advisors ?? []).map((u) => ({ value: `advisor:${u.id}`, label: u.full_name })),
          ]} />
        </div>
        <label className="field">Desde<input className="input" type="date" required value={from} max={to || undefined} onChange={(e) => setFrom(e.target.value)} /></label>
        <label className="field">Hasta<input className="input" type="date" required value={to} min={from || undefined} onChange={(e) => setTo(e.target.value)} /></label>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="assign-actions">
        {assignment && <button type="button" className="btn danger" disabled={busy} onClick={() => void remove()}><TrashIcon size={17} />Quitar asignación</button>}
        <button type="submit" className="btn primary" disabled={!choice || busy}>{busy ? 'Guardando…' : 'Guardar planificación'}</button>
      </div>
    </form>
  </Modal>
}
