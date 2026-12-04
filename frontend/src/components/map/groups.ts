// Aggregated sector and district fills over the hexagons, with their sums on hover.
import type { PickingInfo } from '@deck.gl/core'
import { CollisionFilterExtension, type CollisionFilterExtensionProps } from '@deck.gl/extensions'
import { PolygonLayer, TextLayer } from '@deck.gl/layers'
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

export function hoveredGroupCell(groups: ZoneGroup[], h3: string | null | undefined, colorOfGroup: (group: ZoneGroup) => [number, number, number]) {
  if (!h3 || !groups.length) return null
  const group = groups.find((g) => g.members.some((zone) => zone.h3 === h3))
  const zone = group?.members.find((member) => member.h3 === h3)
  return group && zone ? { zone, color: [...colorOfGroup(group), 255] as [number, number, number, number] } : null
}

export function groupLayers({
  groups,
  onSelect,
  dark,
  colorOfGroup,
  metric,
  showZoneNames,
  ring,
  hoveredCell,
  onHoverCell,
}: {
  groups: ZoneGroup[]
  onSelect: (h3: string) => void
  dark?: boolean
  colorOfGroup: (group: ZoneGroup) => [number, number, number]
  metric: string
  showZoneNames: boolean
  /** A zone's outline (clipped at the coast), from layers.ts. */
  ring: (zone: Zone | UnprofitableZone) => [number, number][]
  hoveredCell?: string | null
  onHoverCell?: (h3: string | null) => void
}) {
  if (!groups.length) return []
  const cells: Cell[] = groups.flatMap((group) => group.members.map((zone) => ({ zone, group })))
  const hovered = cells.find((c) => c.zone.h3 === hoveredCell)
  const fillOf = (g: ZoneGroup): [number, number, number, number] => {
    // The group under the cursor gets a little stronger.
    return [...colorOfGroup(g), g === hovered?.group ? 165 : 85]
  }
  const ink: Rgba = dark ? [236, 231, 223, 235] : [34, 57, 92, 235]
  return [
    // One colour per group over the faded hexagons.
    new PolygonLayer<{ group: ZoneGroup; polygon: [number, number][][] }>({
      id: 'groups',
      data: groups.flatMap((group) => group.polygons.map((polygon) => ({ group, polygon }))),
      getPolygon: (d) => d.polygon,
      getFillColor: (d) => fillOf(d.group),
      stroked: false,
      updateTriggers: { getFillColor: [hovered?.group.id, metric, dark] },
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
    ...(showZoneNames ? [new TextLayer<ZoneGroup, CollisionFilterExtensionProps<ZoneGroup>>({
      id: 'group-labels',
      data: groups,
      getPosition: (g) => g.center,
      getText: (g) => g.name,
      getSize: (g) => (g.kind === 'district' ? 14 : 12),
      sizeUnits: 'pixels',
      maxWidth: 13,
      wordBreak: 'break-word',
      lineHeight: 1.15,
      getColor: ink,
      background: true,
      getBackgroundColor: dark ? [30, 32, 38, 238] : [255, 255, 255, 238],
      getBorderColor: dark ? [115, 120, 130, 180] : [210, 212, 216, 190],
      getBorderWidth: 1,
      backgroundBorderRadius: 5,
      backgroundPadding: [6, 4],
      fontFamily: 'Archivo, system-ui, sans-serif',
      fontWeight: 600,
      characterSet: 'auto',
      fontSettings: { sdf: true },
      getCollisionPriority: (g) => g.sums.zones,
      collisionGroup: 'group-labels',
      extensions: [new CollisionFilterExtension()],
      updateTriggers: { getColor: [dark], getBackgroundColor: [dark], getBorderColor: [dark] },
    })] : []),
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
