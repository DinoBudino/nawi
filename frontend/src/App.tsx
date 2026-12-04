import { useCallback, useEffect, useMemo, useState } from 'react'
import { api, type Branch, type MapAction } from './api'
import { CatalogModal } from './components/catalog/CatalogModal'
import { ModalPresence } from './views/ModalPresence'
import { AssistantPanel, type AssistantRequest } from './components/assistant/AssistantPanel'
import { compareTarget } from './components/assistant/questions'
import { MapView } from './components/map/MapView'
import { FilterBar } from './components/filters/FilterBar'
import { Legends } from './components/map/Legends'
import type { MapFocus } from './components/map/layers'
import type { MapMetric } from './components/map/metrics'
import type { Grouping } from './components/map/groups'
import { SearchBox } from './components/map/SearchBox'
import type { SearchResult } from './components/map/search'
import { ChatIcon } from './components/icons'
import { LoadingState } from './views/LoadingState'
import { RankingPanel } from './components/ranking/RankingPanel'
import { TopBar, type NavItem } from './components/TopBar'
import { ZoneCard } from './components/zone/ZoneCard'
import { ZoneDrawer } from './components/zone/ZoneDrawer'
import { useZoneDetail } from './hooks/useZoneDetail'
import { useZones } from './hooks/useZones'
import { MAX_FICHAS, openFichas } from './fichas'
import {
  DEFAULT_DISTANCE,
  NEAR_BRANCH_MINUTES,
  NO_FILTERS,
  RELIABLE_CERTAINTY,
  activeFilters,
  applyFilters,
  filteredSummary,
  type Distance,
  type ZoneFilterState,
} from './filters'
import { downloadText, zonesToCsv } from './format'
import { homeBranch, useSession } from './session'
import type { Theme } from './theme'

const DEFAULT_WEIGHT = 0 // inclusion share of the priority when the map opens

type Props = {
  theme: Theme
  onToggleTheme: () => void
  nav: NavItem[]
  view: string
  onNavigate: (id: string) => void
  /** Show only these zones (an advisor's assigned zones). */
  onlyZones?: Set<string> | null
  /** Extra button on the zone card, e.g. "Asignar zona" for a branch leader. */
  zoneAction?: { label: string; run: (h3: string, name: string) => void } | null
  defaultDistance?: Distance
}

/** The map workspace: filters, map, ranking, zone card and the assistant. */
export default function App({
  theme,
  onToggleTheme: toggleTheme,
  nav,
  view,
  onNavigate,
  onlyZones = null,
  zoneAction = null,
  defaultDistance = DEFAULT_DISTANCE,
}: Props) {
  const { user } = useSession()
  // The catalogue is for branch leaders and the zonal head.
  const canSeeCatalog = user.role !== 'asesor'
  const openCatalog = canSeeCatalog ? () => setCatalogOpen(true) : undefined
  const [catalogOpen, setCatalogOpen] = useState(false)
  const [catalogVersion, setCatalogVersion] = useState(0)
  const catalogChanged = useCallback(() => setCatalogVersion((v) => v + 1), [])
  const [metric, setMetric] = useState<MapMetric>('priority')
  const [grouping, setGrouping] = useState<Grouping>('none') // EXPERIMENT
  const [showZoneNames, setShowZoneNames] = useState(true)
  const [inclusionWeight, setInclusionWeight] = useState(DEFAULT_WEIGHT)
  const [distance, setDistance] = useState<Distance>(defaultDistance)
  const [filters, setFilters] = useState<ZoneFilterState>(NO_FILTERS)
  const [selected, setSelected] = useState<string | null>(null)
  const [highlighted, setHighlighted] = useState<Set<string>>(new Set())
  const [branches, setBranches] = useState<Branch[]>([])
  const [branch, setBranch] = useState<string | null>(homeBranch(user)) // minutes are measured from it
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [focus, setFocus] = useState<MapFocus | null>(null)
  const [assistantBusy, setAssistantBusy] = useState(false)
  const [chatOpen, setChatOpen] = useState(() => localStorage.getItem('nawi-chat-open') !== 'false')
  const toggleChat = useCallback(() => {
    setChatOpen((open) => {
      localStorage.setItem('nawi-chat-open', String(!open))
      return !open
    })
  }, [])
  const [assistantRequest, setAssistantRequest] = useState<AssistantRequest | null>(null)

  const maxMinutes = distance
  const { data, error } = useZones({
    branch,
    inclusion_weight: inclusionWeight,
    max_minutes: maxMinutes,
    only_profitable: true,
  })
  // Distance and positive margin are applied by the API; the other filters here.
  const zones = useMemo(() => {
    const all = applyFilters(data?.zones ?? [], filters)
    return onlyZones ? all.filter((z) => onlyZones.has(z.h3)) : all
  }, [data, filters, onlyZones])
  // Non-profitable zones drawn apart (grey / dashed); they follow only the district filter.
  const unprofitable = useMemo(
    () => (data?.unprofitable ?? []).filter((z) =>
      z.certainty >= RELIABLE_CERTAINTY && (!filters.district || z.district === filters.district)),
    [data, filters.district],
  )
  const districts = useMemo(
    () => [...new Set((data?.zones ?? []).map((z) => z.district))].sort((a, b) => a.localeCompare(b)),
    [data],
  )
  const summary = useMemo(() => (data ? filteredSummary(data.summary, zones) : null), [data, zones])

  // Choosing a district moves the map to its zones (they may sit at the edge of the view).
  const [lastDistrict, setLastDistrict] = useState<string | null>(null)
  if (filters.district !== lastDistrict) {
    setLastDistrict(filters.district)
    if (filters.district && zones.length > 0) {
      const lat = zones.reduce((s, z) => s + z.lat, 0) / zones.length
      const lng = zones.reduce((s, z) => s + z.lng, 0) / zones.length
      setFocus({ lat, lng, zoom: 13, label: filters.district })
    }
  }
  const synthetic = data?.synthetic ?? true

  const home = homeBranch(user)
  const changed =
    activeFilters(filters) > 0 ||
    distance !== defaultDistance ||
    branch !== home ||
    metric !== 'priority' ||
    grouping !== 'none' ||
    inclusionWeight !== DEFAULT_WEIGHT
  const clearAll = useCallback(() => {
    setFilters(NO_FILTERS)
    setDistance(defaultDistance)
    setBranch(home)
    setMetric('priority')
    setGrouping('none')
    setShowZoneNames(true)
    setInclusionWeight(DEFAULT_WEIGHT)
  }, [defaultDistance, home])

  // The weight only changes the priority, so show the layer where its effect is visible.
  const changeWeight = useCallback((weight: number) => {
    setInclusionWeight(weight)
    setMetric('priority')
  }, [])

  const downloadFichas = useCallback(() => {
    const ranks = new Map(zones.map((z, i) => [z.h3, i + 1]))
    void openFichas(
      zones.map((z) => z.h3),
      (h3) => api.zone(h3, inclusionWeight, branch).then((r) => r.zone),
      { title: `Fichas de zonas · ${branch ?? 'todas las tiendas'}`, ranks },
    )
  }, [zones, inclusionWeight, branch])
  const exportCsv = useCallback(
    () => downloadText('nawi-zonas-priorizadas.csv', zonesToCsv(zones, synthetic)),
    [zones, synthetic],
  )
  const { zone: detail, previousZone, loading: detailLoading } = useZoneDetail(selected, inclusionWeight, branch, catalogVersion)
  const visibleZone = detail ?? previousZone
  const zonePending = detailLoading || (visibleZone !== null && visibleZone.h3 !== selected)
  const compareWith = detail ? compareTarget(detail, zones) : null
  const compare = useCallback(() => {
    if (!detail || !compareWith) return
    setAssistantRequest({ id: Date.now(), text: `Compara ${detail.name} con ${compareWith.name}` })
    setChatOpen(true) // the answer shows in the chat
  }, [detail, compareWith])

  // Branches load once the API answers (it may still be starting when the page opens).
  const apiUp = data !== null
  useEffect(() => {
    if (!apiUp) return
    api.branches().then((b) => setBranches(b.branches)).catch(() => setBranches([]))
  }, [apiUp])

  const select = useCallback((h3: string) => {
    setSelected(h3)
    setHighlighted(new Set())
  }, [])

  const openZone = useCallback((h3: string) => {
    setSelected(h3)
    setDrawerOpen(false)
  }, [])

  // The agency the minutes are measured from; the map goes to it.
  const changeBranch = useCallback(
    (name: string | null) => {
      if (user.role !== 'jefe_zonal') return
      setBranch(name)
      const found = branches.find((b) => b.name === name)
      if (found) setFocus({ lat: found.lat, lng: found.lng, zoom: 13.5, label: found.name })
    },
    [branches, user.role],
  )

  /** Take the user where the search result points. */
  const pickResult = useCallback(
    (result: SearchResult) => {
      if (result.kind === 'district') setFilters((f) => ({ ...f, district: result.district }))
      else if (result.kind === 'zone') openZone(result.h3)
      else {
        const { lat, lng, name } = result.branch
        setSelected(null)
        setDrawerOpen(false)
        setFocus({ lat, lng, zoom: 17.5, label: name })
      }
    },
    [openZone],
  )

  /** Apply what the assistant asked the map to do. */
  const applyActions = useCallback((actions: MapAction[]) => {
    for (const action of actions) {
      if (action.action === 'highlight') setHighlighted(new Set(action.h3))
      else if (action.action === 'focus') setFocus({ ...action })
      else if (action.action === 'select_zone') openZone(action.h3)
      else if (action.action === 'set_view') {
        if (action.inclusion_weight !== null) setInclusionWeight(action.inclusion_weight)
        if (action.layer !== null) setMetric(action.layer)
        if (action.near_branch !== null) setDistance(action.near_branch ? NEAR_BRANCH_MINUTES : null)
      }
    }
  }, [openZone])

  const closeZone = useCallback(() => {
    setSelected(null)
    setDrawerOpen(false)
  }, [])

  // Escape closes the drawer first, then the card.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      if (drawerOpen) setDrawerOpen(false)
      else closeZone()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [drawerOpen, closeZone])

  return (
    <div className={`app ${chatOpen ? '' : 'chat-closed'}`}>
      <TopBar
        synthetic
        theme={theme}
        onToggleTheme={toggleTheme}
        nav={nav}
        view={view}
        onNavigate={onNavigate}
        onOpenCatalog={openCatalog}
        chatOpen={chatOpen}
        onToggleChat={toggleChat}
      />
      <ModalPresence open={catalogOpen && canSeeCatalog}>
        {catalogOpen && canSeeCatalog && <CatalogModal onClose={() => setCatalogOpen(false)} onChanged={catalogChanged} />}
      </ModalPresence>
      <div className="workspace">
        <FilterBar
          zones={zones}
          branches={branches}
          districts={districts}
          filters={filters}
          onFiltersChange={setFilters}
          branch={branch}
          onBranchChange={changeBranch}
          distance={distance}
          onDistanceChange={setDistance}
          metric={metric}
          onMetricChange={setMetric}
          grouping={grouping}
          onGroupingChange={setGrouping}
          showZoneNames={showZoneNames}
          onShowZoneNamesChange={setShowZoneNames}
          inclusionWeight={inclusionWeight}
          onInclusionWeightChange={changeWeight}
          onExportCsv={exportCsv}
          onDownloadFichas={downloadFichas}
          fichas={Math.min(MAX_FICHAS, zones.length)}
          hiddenUnprofitable={filters.district ? undefined : summary?.hidden_unprofitable}
          onClearAll={clearAll}
          changed={changed}
          initialBranch={home}
          initialDistance={defaultDistance}
          initialWeight={DEFAULT_WEIGHT}
        />
        <MapView
          zones={zones}
          unprofitable={unprofitable}
          branches={branches}
          metric={metric}
          grouping={user.role === 'asesor' ? 'none' : grouping}
          showZoneNames={showZoneNames}
          highlighted={highlighted}
          selected={selected}
          onSelect={select}
          summary={summary}
          dark={theme === 'dark'}
          focus={focus}
          toolbar={
            <div className="map-col">
              <SearchBox
                zones={zones}
                unprofitable={unprofitable}
                branches={user.role === 'jefe_zonal' ? branches : []}
                districts={districts}
                onPick={pickResult}
              />
              <RankingPanel
                zones={zones}
                summary={summary}
                selected={selected}
                error={error}
                query={{
                  filters: { branch, inclusion_weight: inclusionWeight, max_minutes: maxMinutes, only_profitable: true },
                  district: filters.district,
                  reliable: filters.reliable,
                  allowed_h3: onlyZones ? [...onlyZones] : null,
                }}
                onSelect={select}
                onExportCsv={exportCsv}
              />
            </div>
          }
        >
          {!data && !error && <div className="map-loading"><LoadingState label="Cargando mapa…" /></div>}
          <Legends
            metric={metric}
            branches={branches}
            unprofitable={unprofitable}
            grouped={user.role !== 'asesor' && grouping !== 'none'}
          />
          {assistantBusy && <div className="toast">◌ El asistente está consultando el mapa…</div>}
          {visibleZone && (drawerOpen ? (
            <ZoneDrawer
              key={visibleZone.h3}
              zone={visibleZone}
              rank={zones.findIndex((z) => z.h3 === visibleZone.h3) + 1 || null}
              peers={zones}
              synthetic={synthetic}
              compareWith={zonePending ? null : compareWith?.name ?? null}
              compareRank={compareWith ? zones.indexOf(compareWith) + 1 : 1}
              onCompare={compare}
              onDownload={() =>
                void openFichas([visibleZone.h3], async () => visibleZone, { title: `Ficha · ${visibleZone.name}` })
              }
              onBack={() => setDrawerOpen(false)}
              onOpenCatalog={openCatalog}
              pending={zonePending}
            />
          ) : (
            <ZoneCard
              key={visibleZone.h3}
              zone={visibleZone}
              compareWith={zonePending ? null : compareWith?.name ?? null}
              onCompare={compare}
              onClose={closeZone}
              onOpenDetail={() => setDrawerOpen(true)}
              pending={zonePending}
              action={zoneAction ? { label: zoneAction.label, run: () => zoneAction.run(visibleZone.h3, visibleZone.name) } : null}
            />
          ))}
        </MapView>
        {!chatOpen && (
          <button className="chat-handle" onClick={toggleChat} title="Mostrar el asistente" aria-label="Mostrar el asistente">
            <ChatIcon size={18} />
            <span>Asistente</span>
          </button>
        )}
      </div>
      <div className="assistant-slot">
        <AssistantPanel
          context={{
            branch,
            inclusion_weight: inclusionWeight,
            max_minutes: maxMinutes,
            layer: metric,
            selected_zone: selected,
          }}
          zones={zones}
          selectedZone={detail}
          request={assistantRequest}
          onActions={applyActions}
          onSelectZone={openZone}
          onBusyChange={setAssistantBusy}
          open={chatOpen}
          onClose={toggleChat}
        />
      </div>
    </div>
  )
}
