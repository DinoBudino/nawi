import { useState, type FormEvent } from 'react'
import { api, ApiError, type Activity, type ActivityResult, type Channel } from '../api'
import { CHANNEL_LABELS, formatDateTime, formatSoles, RESULT_LABELS } from './labels'

/** Who the activity is about: a person (portfolio client or prospect) or a business of a zone. */
export type ActivityTarget = { dni: string } | { ruc: string }

export function ActivityHistory({ rows, empty }: { rows: Activity[]; empty: string }) {
  return (
    <section className="block">
      <h3>Gestiones</h3>
      {rows.length === 0 ? (
        <p className="small">{empty}</p>
      ) : (
        <ul className="history">
          {rows.map((a) => (
            <li key={a.id}>
              <span className="mono small">{formatDateTime(a.at)}</span>
              <b>{RESULT_LABELS[a.result]}</b>
              <span className="small">
                {CHANNEL_LABELS[a.channel]} · {a.advisor_name}
                {a.amount ? ` · ${formatSoles(a.amount)}` : ''}
                {a.notes ? ` · ${a.notes}` : ''}
                {a.is_synthetic ? ' · histórico sintético' : ''}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

const RESULTS = Object.keys(RESULT_LABELS) as ActivityResult[]
const CHANNELS = Object.keys(CHANNEL_LABELS) as Channel[]

export function ActivityForm({ target, onRecorded }: { target: ActivityTarget; onRecorded: () => void }) {
  const [channel, setChannel] = useState<Channel>('visita')
  const [result, setResult] = useState<ActivityResult>('contactado')
  const [amount, setAmount] = useState('')
  const [notes, setNotes] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<string | null>(null)

  const submit = (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setMessage(null)
    api
      .recordActivity({
        ...target,
        channel,
        result,
        amount: result === 'desembolsado' ? Number(amount) : null,
        notes: notes.trim() || null,
      })
      .then(() => {
        setMessage('Gestión registrada')
        setNotes('')
        setAmount('')
        onRecorded()
      })
      .catch((err: unknown) => setMessage(err instanceof ApiError ? (err.detail ?? err.message) : 'Error'))
      .finally(() => setBusy(false))
  }

  return (
    <form className="block activity-form" onSubmit={submit}>
      <h3>Registrar gestión</h3>
      <div className="row wrap">
        <label className="field">
          <span className="label">Canal</span>
          <select className="select" value={channel} onChange={(e) => setChannel(e.target.value as Channel)}>
            {CHANNELS.map((c) => (
              <option key={c} value={c}>
                {CHANNEL_LABELS[c]}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          <span className="label">Resultado</span>
          <select className="select" value={result} onChange={(e) => setResult(e.target.value as ActivityResult)}>
            {RESULTS.map((r) => (
              <option key={r} value={r}>
                {RESULT_LABELS[r]}
              </option>
            ))}
          </select>
        </label>
        {result === 'desembolsado' && (
          <label className="field">
            <span className="label">Monto desembolsado (S/)</span>
            <input
              className="search"
              type="number"
              min={1}
              step="0.01"
              required
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
            />
          </label>
        )}
        <label className="field grow">
          <span className="label">Nota</span>
          <input className="search" maxLength={500} value={notes} onChange={(e) => setNotes(e.target.value)} />
        </label>
      </div>
      <div className="row">
        <button className="btn primary" disabled={busy}>
          {busy ? 'Guardando…' : 'Guardar gestión'}
        </button>
        {message && <span className="small" role="status">{message}</span>}
      </div>
    </form>
  )
}
