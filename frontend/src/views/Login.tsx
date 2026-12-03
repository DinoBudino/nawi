import { useState, type FormEvent } from 'react'
import { api, ApiError, type User } from '../api'

const PROFILES = [
  { user: 'asesor.institucional1', label: 'Asesor de negocios', hint: 'Sede Institucional' },
  { user: 'lider.institucional', label: 'Líder administrador', hint: 'Sede Institucional' },
  { user: 'jefe.zonal', label: 'Jefe zonal', hint: 'Sede 2 · 7 tiendas' },
]

export function Login({ onSignedIn }: { onSignedIn: (user: User) => void }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const submit = (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    api
      .login(username, password)
      .then(onSignedIn)
      .catch((err: unknown) => {
        if (err instanceof ApiError && err.status === 401) setError('Usuario o contraseña incorrectos')
        else if (err instanceof ApiError && err.status === 503) setError(err.detail ?? 'Base de datos no disponible')
        else setError('No se pudo conectar con la API. ¿Está corriendo?')
      })
      .finally(() => setBusy(false))
  }

  return (
    <div className="login">
      <form className="card login-card" onSubmit={submit}>
        <div className="logo">ÑAWI</div>
        <h1>Inteligencia territorial</h1>
        <p className="small">Caja Trujillo · piloto Sede 2 · datos de personas sintéticos</p>
        <label className="field">
          <span className="label">Usuario</span>
          <input
            className="search"
            autoComplete="username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            autoFocus
          />
        </label>
        <label className="field">
          <span className="label">Contraseña</span>
          <input
            className="search"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="btn primary" disabled={busy || !username || !password}>
          {busy ? 'Entrando…' : 'Entrar'}
        </button>
        <div className="login-profiles">
          <span className="sec">Usuarios de demostración</span>
          {PROFILES.map((p) => (
            <button type="button" key={p.user} className="chip" onClick={() => setUsername(p.user)}>
              <b>{p.label}</b> <span className="small">{p.user} · {p.hint}</span>
            </button>
          ))}
          <span className="small">La contraseña es DEMO_PASSWORD del archivo .env</span>
        </div>
      </form>
    </div>
  )
}
