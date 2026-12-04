import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { initials, PILOT_BRANCH, SCOPE, useSession } from '../session'
import type { Theme } from '../theme'
import { BookIcon, ChatIcon, ChevronIcon, MapIcon, MoonIcon, PortfolioIcon, PotentialIcon, ProgressIcon, StoreIcon, SunIcon, TeamIcon } from './icons'
import { NawiLogo } from './NawiLogo'

export type NavItem = { id: string; label: string }

let previousIndicator: { left: number; width: number } | null = null

function navIcon(id: string) {
  if (id === 'mapa' || id === 'zonas') return <MapIcon size={16} />
  if (id === 'cartera') return <PortfolioIcon size={16} />
  if (id === 'avance' || id === 'equipo') return <ProgressIcon size={16} />
  if (id === 'asignaciones') return <TeamIcon size={16} />
  if (id === 'tiendas') return <StoreIcon size={16} />
  if (id === 'potenciales') return <PotentialIcon size={16} />
  return null
}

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
  const [userMenuOpen, setUserMenuOpen] = useState(false)
  const userMenuRef = useRef<HTMLDivElement>(null)
  const userTriggerRef = useRef<HTMLButtonElement>(null)
  const navRef = useRef<HTMLElement>(null)
  const indicatorRef = useRef<HTMLSpanElement>(null)

  useLayoutEffect(() => {
    const navElement = navRef.current
    const indicator = indicatorRef.current
    if (!navElement || !indicator) return
    const active = navElement.querySelector<HTMLButtonElement>('button[aria-current="page"]')
    if (!active) return
    const next = { left: active.offsetLeft, width: active.offsetWidth }
    const previous = previousIndicator
    indicator.style.transition = 'none'
    indicator.style.transform = `translateX(${previous?.left ?? next.left}px)`
    indicator.style.width = `${previous?.width ?? next.width}px`
    indicator.getBoundingClientRect()
    const frame = window.requestAnimationFrame(() => {
      indicator.style.transition = ''
      indicator.style.transform = `translateX(${next.left}px)`
      indicator.style.width = `${next.width}px`
      previousIndicator = next
    })
    return () => window.cancelAnimationFrame(frame)
  }, [nav, view])

  useEffect(() => {
    const alignIndicator = () => {
      const active = navRef.current?.querySelector<HTMLButtonElement>('button[aria-current="page"]')
      const indicator = indicatorRef.current
      if (!active || !indicator) return
      previousIndicator = { left: active.offsetLeft, width: active.offsetWidth }
      indicator.style.transition = 'none'
      indicator.style.transform = `translateX(${active.offsetLeft}px)`
      indicator.style.width = `${active.offsetWidth}px`
    }
    window.addEventListener('resize', alignIndicator)
    return () => window.removeEventListener('resize', alignIndicator)
  }, [view])

  useEffect(() => {
    if (!userMenuOpen) return
    const onPointerDown = (event: PointerEvent) => {
      if (!userMenuRef.current?.contains(event.target as Node)) setUserMenuOpen(false)
    }
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      event.stopPropagation()
      setUserMenuOpen(false)
      userTriggerRef.current?.focus()
    }
    document.addEventListener('pointerdown', onPointerDown)
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('pointerdown', onPointerDown)
      document.removeEventListener('keydown', onKeyDown)
    }
  }, [userMenuOpen])
  return (
    <header className="topbar">
      <NawiLogo />
      <span className="vsep" />
      <span className="scope" title="Por ahora solo Trujillo metropolitano">
        {SCOPE}
      </span>
      <nav className="views" aria-label="Vistas" ref={navRef}>
        <span className="views-indicator" ref={indicatorRef} aria-hidden="true" />
        {nav.map((item) => (
          <button
            key={item.id}
            className={item.id === view ? 'on' : ''}
            aria-current={item.id === view ? 'page' : undefined}
            onClick={() => onNavigate(item.id)}
          >
            {navIcon(item.id)}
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
      <div className="user" ref={userMenuRef}>
        <button
          className="user-trigger"
          ref={userTriggerRef}
          title={user.username}
          aria-label={`Opciones de ${user.full_name}`}
          aria-haspopup="menu"
          aria-expanded={userMenuOpen}
          onClick={() => setUserMenuOpen((open) => !open)}
        >
          <span className="avatar">{initials(user.full_name)}</span>
          <span className="user-details">
            {user.role_label}
            <small>
              {user.full_name.split(' ').slice(0, 2).join(' ')} · {place}
              {user.branch === PILOT_BRANCH && ' · piloto'}
            </small>
          </span>
          <ChevronIcon size={14} />
        </button>
        {userMenuOpen && (
          <div className="user-dropdown" role="menu" aria-label="Opciones de usuario">
            <button role="menuitem" onClick={logout}>Salir</button>
          </div>
        )}
      </div>
    </header>
  )
}
