import { PathStyleExtension, type PathStyleExtensionProps } from '@deck.gl/extensions'
import { IconLayer, PathLayer, PolygonLayer, TextLayer } from '@deck.gl/layers'
import { cellToBoundary } from 'h3-js'
import type { Branch, UnprofitableZone, Zone } from '../../api'
import { BRANCH_ROLES, branchRole, houseIconUrl, type BranchRole } from './branches'
import { buildGroups, groupLayers, hoveredGroupCell, type Grouping, type ZoneGroup } from './groups'
import { metricScale, type MapMetric } from './metrics'
import type { AnimatedBorder } from './selectionBorder'

type Rgb = [number, number, number]
type Rgba = [number, number, number, number]

// Low → high, same scale as the prototype. Also used by the legend.
export const COLOR_SCALE: Rgb[] = [
  [252, 239, 192],
  [249, 213, 138],
  [245, 174, 91],
  [236, 107, 63],
  [200, 32, 58],
]
const HEX_ALPHA = 85 // ~33 %: the base map (streets, names) shows through
const DIMMED: Rgba = [200, 200, 200, 45]
const SELECTED_LINE: Rgba = [34, 57, 92, 255]
const SELECTED_LINE_DARK: Rgba = [141, 180, 236, 255]
const DEFAULT_LINE: Rgba = [255, 255, 255, 200] // firmer edge, since the fill is lighter
const DEFAULT_LINE_DARK: Rgba = [18, 17, 16, 200]
const DIMMED_DARK: Rgba = [90, 85, 80, 60]

// Non-profitable zones drawn apart from the ranking. Also used by the legend.
export const SATURATED_FILL: Rgb = [168, 162, 154]
export const INCLUSION_LINE: Rgb = [43, 122, 131]
const SATURATED_FILL_DARK: Rgb = [110, 104, 98]
const INCLUSION_LINE_DARK: Rgb = [110, 196, 205]

const HOUSE_ICONS = Object.fromEntries(
  (Object.keys(BRANCH_ROLES) as BranchRole[]).map((role) => [
    role,
    { url: houseIconUrl(BRANCH_ROLES[role].color), width: 96, height: 112, anchorY: 108 },
  ]),
) as Record<BranchRole, { url: string; width: number; height: number; anchorY: number }>

function scaleColor(value: number, alpha = HEX_ALPHA): Rgba {
  const index = Math.min(COLOR_SCALE.length - 1, Math.floor(value * COLOR_SCALE.length))
  return [...COLOR_SCALE[index], alpha]
}
function groupMetricColor(metric: MapMetric, zones: Zone[], dark = false) {
  const scale = metricScale(metric, zones)
  return (group: ZoneGroup): Rgb => {
    const ranked = group.members.filter((member): member is Zone => !('reason' in member))
    if (!ranked.length) {
      const inclusion = group.members.filter((member) => 'reason' in member && member.reason === 'inclusion').length
      return inclusion > group.members.length / 2
        ? dark ? INCLUSION_LINE_DARK : INCLUSION_LINE
        : dark ? SATURATED_FILL_DARK : SATURATED_FILL
    }
    const average = ranked.reduce((sum, zone) => sum + scale(zone), 0) / ranked.length
    return scaleColor(average).slice(0, 3) as Rgb
  }
}

/** Use the selected hexagon's RGB for the moving border, at full opacity. */
export function selectionColor(
  zone: Zone | UnprofitableZone,
  zones: Zone[],
  metric: MapMetric,
  dark = false,
): Rgba {
  const rgb: Rgb = 'reason' in zone
    ? zone.reason === 'inclusion'
      ? dark ? INCLUSION_LINE_DARK : INCLUSION_LINE
      : dark ? SATURATED_FILL_DARK : SATURATED_FILL
    : scaleColor(metricScale(metric, zones)(zone)).slice(0, 3) as Rgb
  return [rgb[0], rgb[1], rgb[2], 255]
}

/** The zone with this H3 cell among the ranked and the non-profitable ones (both can be selected). */
/** A zone's outline as (lng, lat): clipped at the coast when it reaches the sea. */
export function zoneRing(zone: Pick<Zone, 'h3' | 'outline'>): [number, number][] {
  return zone.outline?.length ? zone.outline : (cellToBoundary(zone.h3, true) as [number, number][])
}

export function findZone(zones: Zone[], unprofitable: UnprofitableZone[] | undefined, h3: string | null) {
  if (!h3) return undefined
  return zones.find((z) => z.h3 === h3) ?? unprofitable?.find((z) => z.h3 === h3)
}

export function mapBorders({ zones, unprofitable = [], metric, dark, grouping = 'none', selected, hoveredCell }: Pick<LayerOptions, 'zones' | 'unprofitable' | 'metric' | 'dark' | 'grouping' | 'selected' | 'hoveredCell'>): AnimatedBorder[] {
  const borders: AnimatedBorder[] = []
  const hovered = grouping !== 'none'
    ? hoveredGroupCell(buildGroups(zones, unprofitable, grouping), hoveredCell, groupMetricColor(metric, zones, dark))
    : null
  const selectedZone = findZone(zones, unprofitable, selected)
  if (selectedZone && selected !== hoveredCell) {
    borders.push({ id: 'selected-border-sweep', ring: zoneRing(selectedZone), color: selectionColor(selectedZone, zones, metric, dark), width: 5 })
  }
  if (hovered) {
    borders.push({ id: 'hover-border-sweep', ring: zoneRing(hovered.zone), color: hovered.color, width: 4 })
  }
  return borders
}

/** A point the map should fly to (new object = new flight). */
export type MapFocus = { lat: number; lng: number; zoom: number; label: string }

export type LayerOptions = {
  zones: Zone[]
  unprofitable?: UnprofitableZone[]
  branches: Branch[]
  metric: MapMetric
  highlighted: Set<string>
  selected: string | null
  onSelect: (h3: string) => void
  focus?: MapFocus | null
  dark?: boolean // dark theme: lighter outlines over the dark base map
  grouping?: Grouping // sector/district fills over the hexagons
  showZoneNames?: boolean
  hoveredCell?: string | null // hexagon under the cursor while grouped
  onHoverCell?: (h3: string | null) => void
}

export function buildLayers({
  zones,
  unprofitable = [],
  branches,
  metric,
  highlighted,
  selected,
  onSelect,
  dark,
  grouping = 'none',
  showZoneNames = true,
  hoveredCell,
  onHoverCell,
}: LayerOptions) {
  const selectedLine = dark ? SELECTED_LINE_DARK : SELECTED_LINE
  const defaultLine = dark ? DEFAULT_LINE_DARK : DEFAULT_LINE
  const dimmed = dark ? DIMMED_DARK : DIMMED
  const scale = metricScale(metric, zones)
  const isDimmed = (h3: string) => highlighted.size > 0 && !highlighted.has(h3)
  const isOutlined = (h3: string) => h3 === selected || highlighted.has(h3)
  const saturatedFill = dark ? SATURATED_FILL_DARK : SATURATED_FILL
  const inclusionLine = dark ? INCLUSION_LINE_DARK : INCLUSION_LINE
  return [
    // Saturated markets in grey; inclusion candidates almost clear, with a dashed edge.
    new PolygonLayer<UnprofitableZone>({
      id: 'unprofitable',
      data: unprofitable,
      getPolygon: (z) => zoneRing(z),
      getFillColor: (z) => grouping !== 'none' ? [0, 0, 0, 0] : z.reason === 'saturated' ? [...saturatedFill, 120] : [...inclusionLine, 8],
      // Inclusion candidates get their edge from the dashed layer below.
      getLineColor: (z) => grouping !== 'none' || z.h3 === selected ? [0, 0, 0, 0] : z.reason === 'saturated' ? defaultLine : [0, 0, 0, 0],
      getLineWidth: 1,
      lineWidthUnits: 'pixels',
      pickable: true,
      onClick: ({ object }) => {
        if (object) onSelect(object.h3)
      },
      updateTriggers: {
        getFillColor: [dark, grouping],
        getLineColor: [selected, dark, grouping],
      },
    }),
    new PathLayer<UnprofitableZone, PathStyleExtensionProps<UnprofitableZone>>({
      id: 'unprofitable-edge',
      data: grouping === 'none' ? unprofitable.filter((z) => z.reason === 'inclusion' && z.h3 !== selected) : [],
      getPath: (z) => {
        const ring = zoneRing(z)
        return [...ring, ring[0]]
      },
      getColor: [...inclusionLine, 230],
      getWidth: 2,
      widthUnits: 'pixels',
      getDashArray: [4, 3], // dash and gap, in line widths
      dashJustified: true,
      extensions: [new PathStyleExtension({ dash: true })],
      updateTriggers: { getColor: [dark] },
    }),
    new PolygonLayer<Zone>({
      id: 'zones',
      data: zones,
      getPolygon: (z) => zoneRing(z),
      getFillColor: (z) => grouping !== 'none' ? [0, 0, 0, 0] : isDimmed(z.h3) ? dimmed : scaleColor(scale(z)),
      getLineColor: (z) => grouping !== 'none' || z.h3 === selected ? [0, 0, 0, 0] : isOutlined(z.h3) ? selectedLine : defaultLine,
      getLineWidth: (z) => (isOutlined(z.h3) ? 2.5 : 1),
      lineWidthUnits: 'pixels',
      pickable: true,
      onClick: ({ object }) => {
        if (object) onSelect(object.h3)
      },
      updateTriggers: {
        getFillColor: [highlighted, metric, zones, dark, grouping],
        getLineColor: [highlighted, selected, dark, grouping],
        getLineWidth: [highlighted, selected],
      },
    }),
    ...groupLayers({
      groups: buildGroups(zones, unprofitable, grouping),
      onSelect,
      dark,
      colorOfGroup: groupMetricColor(metric, zones, dark),
      metric,
      showZoneNames,
      ring: zoneRing,
      hoveredCell,
      onHoverCell,
    }),
    new IconLayer<Branch>({
      id: 'branches',
      data: branches,
      getPosition: (b) => [b.lng, b.lat],
      getIcon: (b) => HOUSE_ICONS[branchRole(b)],
      getSize: (b) => (b.is_pilot ? 38 : 32),
      sizeUnits: 'pixels',
      pickable: true,
    }),
    new TextLayer<Branch>({
      id: 'branch-labels',
      data: branches,
      getPosition: (b) => [b.lng, b.lat],
      getText: (b) => b.name,
      // Size in metres, so the name grows with the zoom: tiny when zoomed out (they cannot cross),
      // readable up close. 26 m fits the closest pair of branches (~260 m) from zoom ~16.
      getSize: 26,
      sizeUnits: 'meters',
      sizeMinPixels: 0,
      sizeMaxPixels: 16,
      getColor: dark ? [236, 231, 223, 255] : [28, 27, 26, 255],
      getTextAnchor: 'start',
      getAlignmentBaseline: 'center',
      getPixelOffset: [18, 0],
      fontFamily: 'Archivo, system-ui, sans-serif',
      fontWeight: 600,
      characterSet: 'auto', // accents: "Víctor Larco"
      // A halo instead of a box: a box has a fixed pixel padding and would not shrink with the text.
      fontSettings: { sdf: true },
      outlineWidth: 3,
      outlineColor: dark ? [27, 26, 24, 255] : [255, 255, 255, 255],
      updateTriggers: { getColor: [dark], outlineColor: [dark] },
    }),
  ]
}
