import { useEffect, useState } from 'react'
import { api, ApiError, type Team } from '../api'
import { Modal } from './Modal'

/** A branch leader hands a zone to one of their teams or to one advisor. */
export function AssignModal({ h3, onClose, onAssigned }: { h3: string; onClose: () => void; onAssigned: () => void }) {
  const [teams, setTeams] = useState<Team[]>([])
  const [zoneName, setZoneName] = useState<string>('')
  const [choice, setChoice] = useState<string>('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api.assignments().then((r) => setTeams(r.teams))
    api.zone(h3).then((r) => setZoneName(r.zone.name)).catch(() => setZoneName(h3))
  }, [h3])

  const submit = () => {
    const [kind, id] = choice.split(':')
    setBusy(true)
    api
      .assign({ h3, team_id: kind === 'team' ? Number(id) : null, advisor_id: kind === 'advisor' ? Number(id) : null })
      .then(onAssigned)
      .catch((e: unknown) => setError(e instanceof ApiError ? (e.detail ?? e.message) : 'Error'))
      .finally(() => setBusy(false))
  }

  return (
    <Modal title={zoneName || 'Asignar zona'} kicker="Asignar zona" onClose={onClose}>
      <p className="small">Elige un equipo completo o un asesor. Si la zona ya estaba asignada en tu tienda, se reemplaza.</p>
      <div className="assign-options">
        {teams.map((t) => (
          <fieldset key={t.id}>
            <label className="radio">
              <input type="radio" name="assignee" value={`team:${t.id}`} checked={choice === `team:${t.id}`} onChange={(e) => setChoice(e.target.value)} />
              <b>{t.name}</b> <span className="small">equipo completo · {t.members.length} asesores</span>
            </label>
            {t.members.map((m) => (
              <label key={m.id} className="radio sub">
                <input type="radio" name="assignee" value={`advisor:${m.id}`} checked={choice === `advisor:${m.id}`} onChange={(e) => setChoice(e.target.value)} />
                {m.full_name}
              </label>
            ))}
          </fieldset>
        ))}
      </div>
      {error && <p className="error">{error}</p>}
      <div className="row">
        <button className="btn primary" disabled={!choice || busy} onClick={submit}>
          Asignar
        </button>
        <button className="btn ghost" onClick={onClose}>
          Cancelar
        </button>
      </div>
    </Modal>
  )
}
