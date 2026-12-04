import { useCallback, useEffect, useMemo, useState } from 'react'
import { api, type Role } from './api'
import App from './App'
import { TopBar, type NavItem } from './components/TopBar'
import { useSession } from './session'
import type { Theme } from './theme'
import { AssignModal } from './views/AssignModal'
import { ModalPresence } from './views/ModalPresence'
import { AssignmentsView } from './views/AssignmentsView'
import { PortfolioView } from './views/PortfolioView'
import { ProgressView } from './views/ProgressView'
import { ProspectsView } from './views/ProspectsView'

/** What each role sees, in tab order. The API enforces the same limits. */
const NAV: Record<Role, NavItem[]> = {
  asesor: [
    { id: 'cartera', label: 'Mi cartera' },
    { id: 'avance', label: 'Mi avance' },
    { id: 'zonas', label: 'Mis zonas' },
  ],
  lider: [
    { id: 'mapa', label: 'Mapa' },
    { id: 'asignaciones', label: 'Gestión de asesores' },
    { id: 'equipo', label: 'Avance del equipo' },
    { id: 'cartera', label: 'Cartera' },
  ],
  jefe_zonal: [
    { id: 'mapa', label: 'Mapa' },
    { id: 'tiendas', label: 'Avance por tienda' },
    { id: 'potenciales', label: 'Potenciales' },
  ],
}

const MAP_VIEWS = new Set(['mapa', 'zonas'])

function viewFromHash(items: NavItem[]): string {
  const id = window.location.hash.replace(/^#\/?/, '')
  return items.some((i) => i.id === id) ? id : items[0].id
}

export function Shell({ theme, onToggleTheme }: { theme: Theme; onToggleTheme: () => void }) {
  const { user } = useSession()
  const nav = NAV[user.role]
  const [view, setView] = useState(() => viewFromHash(nav))
  const navigate = useCallback((id: string) => {
    window.location.hash = `/${id}`
  }, [])
  useEffect(() => {
    const onHash = () => setView(viewFromHash(nav))
    onHash()
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [nav])

  const [assignVersion, setAssignVersion] = useState(0)

  // "Mis zonas": an advisor's map shows only the zones their leader handed them (directly or
  // through their team), the same zones the assistant talks about.
  const [myZones, setMyZones] = useState<Set<string> | null>(null)
  useEffect(() => {
    if (user.role !== 'asesor') return
    api
      .assignments()
      .then((r) => setMyZones(new Set(r.assignments.map((a) => a.h3))))
      .catch(() => setMyZones(new Set()))
  }, [user.role, assignVersion])

  // A branch leader assigns from the zone card on the map.
  const [assigning, setAssigning] = useState<{ h3: string; name: string } | null>(null)
  const zoneAction = useMemo(
    () => (user.role === 'lider' ? { label: 'Asignar zona a mi equipo', run: (h3: string, name: string) => setAssigning({ h3, name }) } : null),
    [user.role],
  )
  const assigned = useCallback(() => {
    setAssigning(null)
    setAssignVersion((v) => v + 1)
  }, [])

  const modal = (
    <ModalPresence open={Boolean(assigning)}>
      {assigning && <AssignModal h3={assigning.h3} zoneName={assigning.name} onClose={() => setAssigning(null)} onAssigned={assigned} />}
    </ModalPresence>
  )

  if (MAP_VIEWS.has(view)) {
    return (
      <>
        <App
          key={view}
          theme={theme}
          onToggleTheme={onToggleTheme}
          nav={nav}
          view={view}
          onNavigate={navigate}
          onlyZones={view === 'zonas' ? (myZones ?? new Set()) : null}
          defaultDistance={view === 'zonas' ? null : undefined}
          zoneAction={zoneAction}
        />
        {modal}
      </>
    )
  }

  return (
    <div className="app page-mode">
      <TopBar synthetic theme={theme} onToggleTheme={onToggleTheme} nav={nav} view={view} onNavigate={navigate} />
      <main className="page" key={view}>
        {view === 'cartera' && <PortfolioView />}
        {(view === 'avance' || view === 'equipo' || view === 'tiendas') && <ProgressView />}
        {view === 'potenciales' && <ProspectsView />}
        {view === 'asignaciones' && user.role === 'lider' && <AssignmentsView version={assignVersion} onChanged={assigned} />}
      </main>
      {modal}
    </div>
  )
}
