import { CURRENT_USER, DATA_SOURCES, SCOPE } from '../session'
import type { Theme } from '../theme'

type Props = { synthetic: boolean; theme: Theme; onToggleTheme: () => void; onOpenCatalog: () => void }

export function TopBar({ synthetic, theme, onToggleTheme, onOpenCatalog }: Props) {
  return (
    <header className="topbar">
      <span className="logo">ÑAWI</span>
      <span className="vsep" />
      <span className="product">Inteligencia territorial</span>
      <span className="scope" title="Por ahora solo Trujillo metropolitano">
        {SCOPE} ▾
      </span>
      <span className="spacer" />
      <span className="datasrc">
        Datos: {DATA_SOURCES}
        {synthetic && ' — sintéticos'}
      </span>
      <span className="badge concept">CONCEPTO</span>
      <button className="theme-btn" onClick={onOpenCatalog} title="Productos y acciones que Ñawi recomienda por zona">
        ▤ Catálogo
      </button>
      <button
        className="theme-btn"
        onClick={onToggleTheme}
        aria-pressed={theme === 'dark'}
        title={theme === 'dark' ? 'Cambiar a modo claro' : 'Cambiar a modo oscuro'}
      >
        {theme === 'dark' ? '☀ Claro' : '☾ Oscuro'}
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
