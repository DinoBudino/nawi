import { useEffect, useMemo } from 'react'
import { MapboxOverlay } from '@deck.gl/mapbox'
import { Map, NavigationControl, useControl, useMap } from 'react-map-gl/maplibre'
import 'maplibre-gl/dist/maplibre-gl.css'
import { buildLayers, findZone, type LayerOptions } from './layers'
import { CENTER, FOCUS_ZOOM, OPEN_MAP_STYLE, OPEN_MAP_STYLE_DARK, ZOOM } from './config'
import { zoneTooltip } from './tooltip'

function DeckOverlay(props: LayerOptions) {
  const overlay = useControl<MapboxOverlay>(
    () => new MapboxOverlay({ interleaved: true, getTooltip: zoneTooltip }),
  )
  const { zones, unprofitable, branches, metric, highlighted, selected, onSelect, dark } = props
  const layers = useMemo(
    () => buildLayers({ zones, unprofitable, branches, metric, highlighted, selected, onSelect, dark }),
    [zones, unprofitable, branches, metric, highlighted, selected, onSelect, dark],
  )
  useEffect(() => {
    overlay.setProps({ layers })
  }, [overlay, layers])
  return null
}

/** Flies to the selected zone, or to a point the assistant asked for. */
function FocusCamera({ zones, unprofitable, selected, focus }: Pick<LayerOptions, 'zones' | 'unprofitable' | 'selected' | 'focus'>) {
  const { current: map } = useMap()
  const target = findZone(zones, unprofitable, selected)
  useEffect(() => {
    if (!map || !target) return
    // Offset left so the zone is not hidden behind the card on the right.
    map.flyTo({ center: [target.lng, target.lat], zoom: Math.max(map.getZoom(), FOCUS_ZOOM), offset: [-120, 0], duration: 900 })
  }, [map, target])
  useEffect(() => {
    if (!map || !focus) return
    map.flyTo({ center: [focus.lng, focus.lat], zoom: focus.zoom, duration: 900 })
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
