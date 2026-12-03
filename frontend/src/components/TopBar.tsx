import { CURRENT_USER, SCOPE } from '../session'
import type { Theme } from '../theme'
import { BookIcon, ChatIcon, MoonIcon, SunIcon } from './icons'

type Props = {
  synthetic: boolean
  theme: Theme
  onToggleTheme: () => void
  onOpenCatalog: () => void
  chatOpen: boolean
  onToggleChat: () => void
}

export function TopBar({ synthetic, theme, onToggleTheme, onOpenCatalog, chatOpen, onToggleChat }: Props) {
  return (
    <header className="topbar">
      <span className="logo">ÑAWI</span>
      <span className="vsep" />
      <span className="product">Inteligencia territorial</span>
      <span className="scope" title="Por ahora solo Trujillo metropolitano">
        {SCOPE} ▾
      </span>
      <span className="spacer" />
      <span
        className="badge concept"
        title={synthetic ? 'Diseño conceptual con datos sintéticos de demostración' : 'Diseño conceptual'}
      >
        CONCEPTO
      </span>
      <button
        className={`theme-btn ${chatOpen ? 'active' : ''}`}
        onClick={onToggleChat}
        aria-pressed={chatOpen}
        title={chatOpen ? 'Ocultar el asistente' : 'Mostrar el asistente'}
      >
        <ChatIcon size={15} /> Asistente
      </button>
      <button className="theme-btn" onClick={onOpenCatalog} title="Productos y acciones que Ñawi recomienda por zona">
        <BookIcon size={15} /> Catálogo
      </button>
      <button
        className="theme-btn"
        onClick={onToggleTheme}
        aria-pressed={theme === 'dark'}
        title={theme === 'dark' ? 'Cambiar a modo claro' : 'Cambiar a modo oscuro'}
      >
        {theme === 'dark' ? <SunIcon size={15} /> : <MoonIcon size={15} />} {theme === 'dark' ? 'Claro' : 'Oscuro'}
      </button>
      <div className="user">
        <span className="avatar">{CURRENT_USER.initials}</span>
        <div>
          {CURRENT_USER.role}
          <small>
            {CURRENT_USER.branch}
            {CURRENT_USER.isPilotBranch && ' · tienda piloto'}
          </small>
        </div>
      </div>
    </header>
  )
}
