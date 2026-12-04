import { useEffect, useLayoutEffect, useMemo, useRef } from 'react'
import { MapboxOverlay } from '@deck.gl/mapbox'
import { Map, NavigationControl, useControl, useMap } from 'react-map-gl/maplibre'
import 'maplibre-gl/dist/maplibre-gl.css'
import { buildLayers, findZone, selectionColor, zoneRing, type LayerOptions } from './layers'
import { CENTER, FOCUS_ZOOM, OPEN_MAP_STYLE, OPEN_MAP_STYLE_DARK, ZOOM } from './config'
import { CAMERA_MOVE_MS, ZONE_CARD_OFFSET_PX, easeOutCubic, zoneInComfortableView } from './motion'
import { animateSelectionBorder } from './selectionBorder'
import { zoneTooltip } from './tooltip'

function DeckOverlay(props: LayerOptions) {
  const overlay = useControl<MapboxOverlay>(
    () => new MapboxOverlay({ interleaved: true, getTooltip: zoneTooltip }),
  )
  const { zones, unprofitable, branches, metric, highlighted, selected, onSelect, dark, grouping, hoveredCell, onHoverCell } = props
  const layers = useMemo(
    () => buildLayers({ zones, unprofitable, branches, metric, highlighted, selected, onSelect, dark, grouping, hoveredCell, onHoverCell }),
    [zones, unprofitable, branches, metric, highlighted, selected, onSelect, dark, grouping, hoveredCell, onHoverCell],
  )
  useLayoutEffect(() => {
    const zone = findZone(zones, unprofitable, selected)
    if (!zone || !selected) {
      overlay.setProps({ layers })
      return
    }
    const iconIndex = layers.findIndex((layer) => layer.id === 'branches')
    return animateSelectionBorder(zoneRing(zone), selectionColor(zone, zones, metric, dark), (border) =>
      overlay.setProps({ layers: [...layers.slice(0, iconIndex), border, ...layers.slice(iconIndex)] }),
    )
  }, [overlay, layers, zones, unprofitable, selected, metric, dark])
  return null
}

/** Flies to the selected zone, or to a point the assistant asked for. */
function FocusCamera({ zones, unprofitable, selected, focus }: Pick<LayerOptions, 'zones' | 'unprofitable' | 'selected' | 'focus'>) {
  const { current: map } = useMap()
  const target = findZone(zones, unprofitable, selected)
  const targetLat = target?.lat
  const targetLng = target?.lng
  const lastSelected = useRef<string | null>(null)
  useEffect(() => {
    if (!selected) {
      lastSelected.current = null
      return
    }
    if (!map || targetLat === undefined || targetLng === undefined || lastSelected.current === selected) return
    const hadSelection = lastSelected.current !== null
    lastSelected.current = selected
    const { clientWidth, clientHeight } = map.getContainer()
    const point = map.project([targetLng, targetLat])
    const currentZoom = map.getZoom()
    if (hadSelection && zoneInComfortableView(point.x, point.y, clientWidth, clientHeight)) return
    // Keep the current scale while moving between selected hexagons.
    map.easeTo({
      center: [targetLng, targetLat],
      zoom: hadSelection ? currentZoom : Math.max(currentZoom, FOCUS_ZOOM),
      offset: [-ZONE_CARD_OFFSET_PX, 0],
      duration: CAMERA_MOVE_MS,
      easing: easeOutCubic,
      essential: true,
    })
    return () => {
      map.stop()
    }
  }, [map, selected, targetLat, targetLng])
  useEffect(() => {
    if (!map || !focus) return
    map.easeTo({ center: [focus.lng, focus.lat], zoom: focus.zoom, duration: CAMERA_MOVE_MS, easing: easeOutCubic, essential: true })
  }, [map, focus])
  return null
}

/** MapLibre + OpenFreeMap: free base map, used by default. */
export function OpenBaseMap(props: LayerOptions) {
  return (
    <Map
      initialViewState={{ latitude: CENTER.lat, longitude: CENTER.lng, zoom: ZOOM }}
      mapStyle={props.dark ? OPEN_MAP_STYLE_DARK : OPEN_MAP_STYLE}
      attributionControl={{ compact: true }}
    >
      <NavigationControl position="bottom-right" showCompass={false} />
      <DeckOverlay {...props} />
      <FocusCamera zones={props.zones} unprofitable={props.unprofitable} selected={props.selected} focus={props.focus} />
    </Map>
  )
}
