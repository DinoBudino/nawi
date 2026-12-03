import { useCallback, useEffect, useMemo, useState } from 'react'
import { api, type Branch, type MapAction } from './api'
import { CatalogModal } from './components/catalog/CatalogModal'
import { AssistantPanel, type AssistantRequest } from './components/assistant/AssistantPanel'
import { compareTarget } from './components/assistant/questions'
import { MapView } from './components/map/MapView'
import type { MapFocus } from './components/map/layers'
import type { MapMetric } from './components/map/metrics'
import { NEAR_BRANCH_MINUTES } from './components/sidebar/FilterChips'
import { Legends } from './components/sidebar/Legends'
import { Sidebar } from './components/sidebar/Sidebar'
import { TopBar } from './components/TopBar'
import { ZoneCard } from './components/zone/ZoneCard'
import { ZoneDrawer } from './components/zone/ZoneDrawer'
import { useZoneDetail } from './hooks/useZoneDetail'
import { useZones } from './hooks/useZones'
import { openFichas } from './fichas'
import { DEFAULT_DISTANCE, NO_FILTERS, applyFilters, filteredSummary, type Distance, type ZoneFilterState } from './filters'
import { CURRENT_USER } from './session'
import { useTheme } from './theme'

export default function App() {
  const [theme, toggleTheme] = useTheme()
  const [catalogOpen, setCatalogOpen] = useState(false)
  const [catalogVersion, setCatalogVersion] = useState(0)
  const catalogChanged = useCallback(() => setCatalogVersion((v) => v + 1), [])
  const [metric, setMetric] = useState<MapMetric>('priority')
  const [inclusionWeight, setInclusionWeight] = useState(0.4)
  const [distance, setDistance] = useState<Distance>(DEFAULT_DISTANCE)
  const [filters, setFilters] = useState<ZoneFilterState>(NO_FILTERS)
  const [selected, setSelected] = useState<string | null>(null)
  const [highlighted, setHighlighted] = useState<Set<string>>(new Set())
  const [branches, setBranches] = useState<Branch[]>([])
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [focus, setFocus] = useState<MapFocus | null>(null)
  const [assistantBusy, setAssistantBusy] = useState(false)
  const [assistantRequest, setAssistantRequest] = useState<AssistantRequest | null>(null)

  const maxMinutes = distance
  const { data, error } = useZones({
    branch: CURRENT_USER.branch,
    inclusion_weight: inclusionWeight,
    max_minutes: maxMinutes,
    only_profitable: true,
  })
  // Distance and positive margin are applied by the API; the other filters here.
  const zones = useMemo(() => applyFilters(data?.zones ?? [], filters), [data, filters])
  // Non-profitable zones drawn apart (grey / dashed); they follow only the district filter.
  const unprofitable = useMemo(
    () => (data?.unprofitable ?? []).filter((z) => !filters.district || z.district === filters.district),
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

  // The weight only changes the priority, so show the layer where its effect is visible.
  const changeWeight = useCallback((weight: number) => {
    setInclusionWeight(weight)
    setMetric('priority')
  }, [])

  const downloadFichas = useCallback(() => {
    const ranks = new Map(zones.map((z, i) => [z.h3, i + 1]))
    void openFichas(
      zones.map((z) => z.h3),
      (h3) => api.zone(h3, inclusionWeight, CURRENT_USER.branch).then((r) => r.zone),
      { title: `Fichas de zonas · ${CURRENT_USER.branch}`, ranks },
    )
  }, [zones, inclusionWeight])
  const { zone: detail } = useZoneDetail(selected, inclusionWeight, CURRENT_USER.branch, catalogVersion)
  const compareWith = detail ? compareTarget(detail, zones) : null
  const compare = useCallback(() => {
    if (detail && compareWith)
      setAssistantRequest({ id: Date.now(), text: `Compara ${detail.name} con ${compareWith.name}` })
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
    <div className="app">
      <TopBar
        synthetic={synthetic}
        theme={theme}
        onToggleTheme={toggleTheme}
        onOpenCatalog={() => setCatalogOpen(true)}
      />
      {catalogOpen && <CatalogModal onClose={() => setCatalogOpen(false)} onChanged={catalogChanged} />}
      <Sidebar
        metric={metric}
        onMetricChange={setMetric}
        inclusionWeight={inclusionWeight}
        onInclusionWeightChange={changeWeight}
        distance={distance}
        onDistanceChange={setDistance}
        filters={filters}
        onFiltersChange={setFilters}
        districts={districts}
        zones={zones}
        summary={summary}
        onDownloadFichas={downloadFichas}
        synthetic={synthetic}
        selected={selected}
        onSelect={select}
        error={error}
      />
      <MapView
        zones={zones}
        unprofitable={unprofitable}
        branches={branches}
        metric={metric}
        highlighted={highlighted}
        selected={selected}
        onSelect={select}
        summary={summary}
        dark={theme === 'dark'}
        focus={focus}
      >
        <Legends metric={metric} branches={branches} unprofitable={unprofitable} />
        {assistantBusy && <div className="toast">◌ El asistente está consultando el mapa…</div>}
        {detail && !drawerOpen && (
          <ZoneCard
            zone={detail}
            compareWith={compareWith?.name ?? null}
            onCompare={compare}
            onClose={closeZone}
            onOpenDetail={() => setDrawerOpen(true)}
          />
        )}
        {detail && drawerOpen && (
          <ZoneDrawer
            zone={detail}
            rank={zones.findIndex((z) => z.h3 === detail.h3) + 1 || null}
            peers={zones}
            synthetic={synthetic}
            compareWith={compareWith?.name ?? null}
            compareRank={compareWith ? zones.indexOf(compareWith) + 1 : 1}
            onCompare={compare}
            onDownload={() =>
              void openFichas([detail.h3], async () => detail, { title: `Ficha · ${detail.name}` })
            }
            onBack={() => setDrawerOpen(false)}
            onOpenCatalog={() => setCatalogOpen(true)}
          />
        )}
      </MapView>
      <AssistantPanel
        context={{
          branch: CURRENT_USER.branch,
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
      />
    </div>
  )
}
