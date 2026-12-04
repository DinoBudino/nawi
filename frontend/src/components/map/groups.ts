// EXPERIMENT: an aggregated view drawn over the hexagons (sector or district), with the sums of
// their figures on hover. The hexagons stay as they are; this only adds an outline layer.
import type { PickingInfo } from '@deck.gl/core'
import { PathLayer, PolygonLayer, TextLayer } from '@deck.gl/layers'
import { cellsToMultiPolygon } from 'h3-js'
import type { UnprofitableZone, Zone } from '../../api'
import { formatMargin, formatNumber } from '../../format'

export type Grouping = 'none' | 'sector' | 'district'

export const GROUPINGS: { id: Grouping; label: string; hint: string }[] = [
  { id: 'none', label: 'Hexágonos', hint: 'Sin agrupar' },
  { id: 'sector', label: 'Sector', hint: 'Zonas del mismo barrio' },
  { id: 'district', label: 'Distrito', hint: 'Zonas del mismo distrito' },
]

type Sums = {
  zones: number
  ranked: number
  population: number
  businesses: number
  potential: number
  served: number
  gap: number
  margin: number
}

export type ZoneGroup = {
  id: string
  name: string
  kind: Exclude<Grouping, 'none'>
  members: (Zone | UnprofitableZone)[]
  sums: Sums
  /** GeoJSON-style polygons, (lng, lat): outer ring first, then holes. */
  polygons: [number, number][][][]
  center: [number, number]
}

/** "Pesqueda 3" → "Pesqueda"; "Urbanización Santa Inés 4" → "Urbanización Santa Inés". */
const sectorOf = (name: string) => name.replace(/\s+\d+$/, '').trim() || name

let cache: { zones: Zone[]; unprofitable: UnprofitableZone[]; grouping: Grouping; groups: ZoneGroup[] } | null = null

/** Groups of the zones on the map; cached, since the hover redraws the layers on every move. */
export function buildGroups(
  zones: Zone[],
  unprofitable: UnprofitableZone[],
  grouping: Grouping,
): ZoneGroup[] {
  if (grouping === 'none') return []
  if (cache && cache.zones === zones && cache.unprofitable === unprofitable && cache.grouping === grouping) {
    return cache.groups
  }
  const all: (Zone | UnprofitableZone)[] = [...zones, ...unprofitable]
  const buckets = new Map<string, (Zone | UnprofitableZone)[]>()
  for (const zone of all) {
    const key = grouping === 'sector' ? sectorOf(zone.name) : zone.district
    const list = buckets.get(key)
    if (list) list.push(zone)
    else buckets.set(key, [zone])
  }
  const groups: ZoneGroup[] = [...buckets.entries()].map(([name, members]) => {
    const sums: Sums = { zones: 0, ranked: 0, population: 0, businesses: 0, potential: 0, served: 0, gap: 0, margin: 0 }
    let lat = 0
    let lng = 0
    for (const z of members) {
      sums.zones += 1
      if (!('reason' in z)) sums.ranked += 1
      sums.population += z.population ?? 0
      sums.businesses += z.businesses ?? 0
      sums.potential += z.potential_p50
      sums.served += z.served
      sums.gap += z.gap
      sums.margin += z.annual_margin
      lat += z.lat
      lng += z.lng
    }
    return {
      id: `${grouping}:${name}`,
      name,
      kind: grouping,
      members,
      sums,
      polygons: cellsToMultiPolygon(
        members.map((z) => z.h3),
        true,
      ) as [number, number][][][],
      center: [lng / members.length, lat / members.length],
    }
  })
  cache = { zones, unprofitable, grouping, groups }
  return groups
}

type Rgba = [number, number, number, number]
type Cell = { zone: Zone | UnprofitableZone; group: ZoneGroup }

export function groupLayers({
  groups,
  onSelect,
  dark,
  palette,
  ring,
  hoveredCell,
  onHoverCell,
}: {
  groups: ZoneGroup[]
  onSelect: (h3: string) => void
  dark?: boolean
  palette: [number, number, number][]
  /** A zone's outline (clipped at the coast), from layers.ts. */
  ring: (zone: Zone | UnprofitableZone) => [number, number][]
  hoveredCell?: string | null
  onHoverCell?: (h3: string | null) => void
}) {
  if (!groups.length) return []
  // Each group gets one colour from its total gap, by rank, so the five steps are all used.
  const order = [...groups].sort((a, b) => a.sums.gap - b.sums.gap).map((g) => g.id)
  const cells: Cell[] = groups.flatMap((group) => group.members.map((zone) => ({ zone, group })))
  const hovered = cells.find((c) => c.zone.h3 === hoveredCell)
  const fillOf = (g: ZoneGroup): Rgba => {
    const step = Math.min(palette.length - 1, Math.floor((order.indexOf(g.id) / order.length) * palette.length))
    // The group under the cursor gets a little stronger.
    return [...palette[step], g === hovered?.group ? 165 : 115]
  }
  const ink: Rgba = dark ? [236, 231, 223, 235] : [34, 57, 92, 235]
  const halo: Rgba = dark ? [18, 17, 16, 170] : [255, 255, 255, 220]
  const rings = groups.flatMap((g) => g.polygons.flatMap((p) => p.map((r) => ({ group: g, ring: r }))))
  const hoveredRing = hovered ? [{ ring: [...ring(hovered.zone), ring(hovered.zone)[0]] }] : []
  return [
    // One colour per group over the faded hexagons.
    new PolygonLayer<{ group: ZoneGroup; polygon: [number, number][][] }>({
      id: 'groups',
      data: groups.flatMap((group) => group.polygons.map((polygon) => ({ group, polygon }))),
      getPolygon: (d) => d.polygon,
      getFillColor: (d) => fillOf(d.group),
      stroked: false,
      updateTriggers: { getFillColor: [hovered?.group.id, dark] },
    }),
    // Group outline with a halo, so it reads over any colour.
    new PathLayer<{ ring: [number, number][] }>({
      id: 'group-edge-halo',
      data: rings,
      getPath: (d) => d.ring,
      getColor: halo,
      getWidth: 5,
      widthUnits: 'pixels',
      jointRounded: true,
      updateTriggers: { getColor: [dark] },
    }),
    new PathLayer<{ ring: [number, number][] }>({
      id: 'group-edge',
      data: rings,
      getPath: (d) => d.ring,
      getColor: ink,
      getWidth: 2,
      widthUnits: 'pixels',
      jointRounded: true,
      updateTriggers: { getColor: [dark] },
    }),
    // The hexagons again, invisible, on top: they take the hover (tooltip with the group's sums
    // and the hexagon's name) and the click (zone card).
    new PolygonLayer<Cell>({
      id: 'group-cells',
      data: cells,
      getPolygon: (c) => ring(c.zone),
      // Alpha 1, not 0: fully transparent polygons are not picked.
      getFillColor: [0, 0, 0, 1],
      stroked: false,
      pickable: true,
      onHover: ({ object }) => onHoverCell?.((object as Cell | undefined)?.zone.h3 ?? null),
      onClick: ({ object }) => {
        if (object) onSelect((object as Cell).zone.h3)
      },
    }),
    // The hexagon under the cursor: a firm edge, like the selected one.
    new PathLayer<{ ring: [number, number][] }>({
      id: 'group-hover-halo',
      data: hoveredRing,
      getPath: (d) => d.ring,
      getColor: halo,
      getWidth: 6,
      widthUnits: 'pixels',
      jointRounded: true,
      updateTriggers: { getColor: [dark] },
    }),
    new PathLayer<{ ring: [number, number][] }>({
      id: 'group-hover',
      data: hoveredRing,
      getPath: (d) => d.ring,
      getColor: ink,
      getWidth: 3,
      widthUnits: 'pixels',
      jointRounded: true,
      updateTriggers: { getColor: [dark] },
    }),
    new TextLayer<ZoneGroup>({
      id: 'group-labels',
      // A one-hexagon sector already reads as its hexagon: label only real groups.
      data: groups.filter((g) => g.kind === 'district' || g.sums.zones > 1),
      getPosition: (g) => g.center,
      getText: (g) => g.name.toUpperCase(),
      getSize: (g) => (g.kind === 'district' ? 60 : 34),
      sizeUnits: 'meters',
      sizeMinPixels: 9,
      sizeMaxPixels: 15,
      getColor: ink,
      fontFamily: 'Archivo, system-ui, sans-serif',
      fontWeight: 700,
      characterSet: 'auto',
      fontSettings: { sdf: true },
      outlineWidth: 3,
      outlineColor: halo,
      updateTriggers: { getColor: [dark], outlineColor: [dark] },
    }),
  ]
}

const escapeHtml = (text: string) => text.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`)

/** Tooltip of a group: the sums of its hexagons. */
export function groupTooltip({ object }: PickingInfo) {
  const cell = object as Cell | null
  const group = cell?.group
  if (!cell || !group) return null
  const s = group.sums
  const kind = group.kind === 'district' ? 'Distrito' : 'Sector'
  const rows: [string, string][] = [
    ['Población', formatNumber(s.population)],
    ['Empresas', formatNumber(s.businesses)],
    ['Clientes potenciales', `~${formatNumber(s.potential)}`],
    ['Ya tienen crédito', formatNumber(s.served)],
    ['Brecha', `~${formatNumber(s.gap)} clientes`],
    ['Margen', `${formatMargin(s.margin)}/año`],
  ]
  const zones = `${s.zones} ${s.zones === 1 ? 'hexágono' : 'hexágonos'}${s.ranked < s.zones ? ` · ${s.ranked} en el ranking` : ''}`
  return {
    html:
      `<span class="group-tip-kind">${kind} · ${zones}</span><b>${escapeHtml(group.name)}</b>` +
      `<table class="group-tip">${rows.map(([k, v]) => `<tr><td>${k}</td><td>${v}</td></tr>`).join('')}</table>` +
      `<span class="group-tip-hint">Suma de sus hexágonos</span>` +
      `<span class="group-tip-cell">Bajo el cursor: <b>${escapeHtml(cell.zone.name)}</b> · clic para ver su ficha</span>`,
    className: 'map-tip',
    style: { background: 'none', padding: '0' },
  }
}
