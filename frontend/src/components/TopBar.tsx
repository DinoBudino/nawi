import type { ReactNode } from 'react'
import { initials, PILOT_BRANCH, SCOPE, useSession } from '../session'
import type { Theme } from '../theme'
import { BookIcon, ChatIcon, MoonIcon, SunIcon } from './icons'
import { NawiLogo } from './NawiLogo'

export type NavItem = { id: string; label: string }

type Props = {
  synthetic: boolean
  theme: Theme
  onToggleTheme: () => void
  nav: NavItem[]
  view: string
  onNavigate: (id: string) => void
  // Map-only controls (hidden on the other views).
  onOpenCatalog?: () => void
  chatOpen?: boolean
  onToggleChat?: () => void
  extra?: ReactNode
}

export function TopBar(props: Props) {
  const { synthetic, theme, onToggleTheme, nav, view, onNavigate, onOpenCatalog, chatOpen, onToggleChat } = props
  const { user, logout } = useSession()
  const place = user.branch ?? user.sede ?? ''
  return (
    <header className="topbar">
      <NawiLogo />
      <span className="vsep" />
      <span className="scope" title="Por ahora solo Trujillo metropolitano">
        {SCOPE}
      </span>
      <nav className="views" aria-label="Vistas">
        {nav.map((item) => (
          <button
            key={item.id}
            className={item.id === view ? 'on' : ''}
            aria-current={item.id === view ? 'page' : undefined}
            onClick={() => onNavigate(item.id)}
          >
            {item.label}
          </button>
        ))}
      </nav>
      <span className="spacer" />
      <span
        className="badge concept"
        title={synthetic ? 'Clientes, RCC y gestiones son datos sintéticos de demostración' : 'Diseño conceptual'}
      >
        {synthetic ? 'SINTÉTICO' : 'CONCEPTO'}
      </span>
      {onToggleChat && (
        <button
          className={`theme-btn ${chatOpen ? 'active' : ''}`}
          onClick={onToggleChat}
          aria-pressed={chatOpen}
          title={chatOpen ? 'Ocultar el asistente' : 'Mostrar el asistente'}
        >
          <ChatIcon size={15} /> Asistente
        </button>
      )}
      {onOpenCatalog && (
        <button className="theme-btn" onClick={onOpenCatalog} title="Productos y acciones que Ñawi recomienda por zona">
          <BookIcon size={15} /> Criterios
        </button>
      )}
      <button
        className="theme-btn"
        onClick={onToggleTheme}
        aria-pressed={theme === 'dark'}
        title={theme === 'dark' ? 'Cambiar a modo claro' : 'Cambiar a modo oscuro'}
      >
        {theme === 'dark' ? <SunIcon size={15} /> : <MoonIcon size={15} />}
      </button>
      {props.extra}
      <div className="user" title={user.username}>
        <span className="avatar">{initials(user.full_name)}</span>
        <div>
          {user.role_label}
          <small>
            {user.full_name.split(' ').slice(0, 2).join(' ')} · {place}
            {user.branch === PILOT_BRANCH && ' · piloto'}
          </small>
        </div>
        <button className="theme-btn" onClick={logout} title="Cerrar sesión">
          Salir
        </button>
      </div>
    </header>
  )
}
