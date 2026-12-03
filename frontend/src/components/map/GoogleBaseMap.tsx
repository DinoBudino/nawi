import { useEffect, useMemo, useRef, useState } from 'react'
import { GoogleMapsOverlay } from '@deck.gl/google-maps'
import { APIProvider, ColorScheme, ControlPosition, Map, useMap } from '@vis.gl/react-google-maps'
import { buildLayers, findZone, type LayerOptions } from './layers'
import { CENTER, FOCUS_ZOOM, ZOOM } from './config'
import { flyGoogle } from './flyTo'
import { zoneTooltip } from './tooltip'

type Camera = { center: { lat: number; lng: number }; zoom: number }

/**
 * Zone layers on top of the map. `carried`: the map was recreated for a theme change and
 * already has the right camera, so the current selection/focus must not move it again
 * (that is what made the hexagons jump in size after the fade).
 */
function DeckOverlay({ carried, ...props }: LayerOptions & { carried: boolean }) {
  const map = useMap()
  const overlay = useMemo(() => new GoogleMapsOverlay({ interleaved: true, getTooltip: zoneTooltip }), [])
  const { zones, unprofitable, branches, metric, highlighted, selected, onSelect, dark, focus } = props
  useEffect(() => {
    if (!map) return
    overlay.setMap(map)
    return () => overlay.setMap(null)
  }, [map, overlay])
  useEffect(() => {
    overlay.setProps({
      layers: buildLayers({ zones, unprofitable, branches, metric, highlighted, selected, onSelect, dark }),
    })
  }, [overlay, zones, unprofitable, branches, metric, highlighted, selected, onSelect, dark])

  const target = findZone(zones, unprofitable, selected)
  const lastTarget = useRef(carried ? target : undefined)
  useEffect(() => {
    if (!map || !target || target === lastTarget.current) return
    lastTarget.current = target
    // The ranking (left) and the zone card (right) leave the middle of the map free.
    return flyGoogle(map, { lat: target.lat, lng: target.lng, zoom: FOCUS_ZOOM }, { keepZoom: true })
  }, [map, target])

  const lastFocus = useRef(carried ? focus : null)
  useEffect(() => {
    if (!map || !focus || focus === lastFocus.current) return
    lastFocus.current = focus
    return flyGoogle(map, { lat: focus.lat, lng: focus.lng, zoom: focus.zoom })
  }, [map, focus])
  return null
}

const FADE_MS = 450
const nextFrames = (fn: () => void) => requestAnimationFrame(() => requestAnimationFrame(fn))

type ThemedMapProps = {
  layers: LayerOptions
  mapId: string
  dark: boolean
  incoming: boolean // created for a theme change: starts hidden, copies `camera`
  camera: Camera
  onCamera: (camera: Camera) => void
  onLoaded: () => void
  opacity: number
}

function ThemedMap({ layers, mapId, dark, incoming, camera, onCamera, onLoaded, opacity }: ThemedMapProps) {
  const corrected = useRef(false)
  const [start] = useState(camera) // the camera this map was created with
  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        opacity,
        transition: `opacity ${FADE_MS}ms cubic-bezier(0.4, 0, 0.2, 1)`,
      }}
    >
      <Map
        id={dark ? 'nawi-dark' : 'nawi-light'}
        defaultCenter={start.center}
        defaultZoom={start.zoom}
        mapId={mapId}
        colorScheme={dark ? ColorScheme.DARK : ColorScheme.LIGHT}
        onIdle={({ map }) => {
          if (!incoming) {
            const center = map.getCenter()
            const zoom = map.getZoom()
            if (center && zoom !== undefined) onCamera({ center: center.toJSON(), zoom })
            return
          }
          // New map: make sure it is exactly where the old one is, then reveal it once the
          // hexagons have been drawn for that camera.
          const center = map.getCenter()
          const zoom = map.getZoom()
          const off =
            !center ||
            zoom === undefined ||
            Math.abs(zoom - start.zoom) > 0.01 ||
            Math.abs(center.lat() - start.center.lat) > 1e-5 ||
            Math.abs(center.lng() - start.center.lng) > 1e-5
          if (off && !corrected.current) {
            corrected.current = true // once: the map may clamp the zoom and never match
            map.moveCamera(start)
            return
          }
          nextFrames(onLoaded)
        }}
        gestureHandling="greedy"
        disableDefaultUI
        zoomControl // the rest of the default controls stay off; this one is back
        zoomControlOptions={{ position: ControlPosition.RIGHT_BOTTOM }}
      >
        <DeckOverlay {...layers} dark={dark} carried={incoming} />
      </Map>
    </div>
  )
}

/**
 * Google Maps base map. Optional: needs an API key and a vector Map ID.
 *
 * Google reads `colorScheme` only when the map is created, so a theme change needs a new map.
 * To avoid a flash, the new map is mounted on top of the old one with opacity 0, placed on the
 * same camera, and fades in once its hexagons are drawn; only then is the old one removed.
 */
export function GoogleBaseMap({ apiKey, mapId, ...layers }: LayerOptions & { apiKey: string; mapId: string }) {
  const wanted = Boolean(layers.dark)
  const [settled, setSettled] = useState(wanted) // theme of the map that stays
  const [loadedTheme, setLoadedTheme] = useState<boolean | null>(null) // last new map that finished loading
  const [camera, setCamera] = useState<Camera>({ center: CENTER, zoom: ZOOM })

  const fading = wanted !== settled
  const ready = loadedTheme === wanted

  useEffect(() => {
    if (!fading || ready) return
    const t = setTimeout(() => setLoadedTheme(wanted), 2500) // do not wait forever for the new map
    return () => clearTimeout(t)
  }, [fading, ready, wanted])

  useEffect(() => {
    if (!fading || !ready) return
    const t = setTimeout(() => setSettled(wanted), FADE_MS + 50) // drop the old map after the fade
    return () => clearTimeout(t)
  }, [fading, ready, wanted])

  const themes = fading ? [settled, wanted] : [wanted] // the newest goes on top
  return (
    <APIProvider apiKey={apiKey}>
      {themes.map((dark) => {
        const incoming = fading && dark === wanted
        return (
          <ThemedMap
            key={dark ? 'dark' : 'light'}
            layers={layers}
            mapId={mapId}
            dark={dark}
            incoming={incoming}
            camera={camera}
            onCamera={setCamera}
            onLoaded={() => setLoadedTheme(dark)}
            opacity={incoming && !ready ? 0 : 1}
          />
        )
      })}
    </APIProvider>
  )
}
