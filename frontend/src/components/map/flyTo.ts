import type { useMap } from '@vis.gl/react-google-maps'

type GoogleMap = NonNullable<ReturnType<typeof useMap>>
type Target = { lat: number; lng: number; zoom: number }
type Options = {
  /** Never zoom out: stay at the current zoom if it is already closer. */
  keepZoom?: boolean
  duration?: number
}

const easeInOut = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2)

/**
 * Smooth camera flight for Google vector maps, which only jump when asked to change the zoom.
 * Like MapLibre's `flyTo`: when the destination is far, it first pulls back and then zooms in,
 * so the user sees where the map is going. Returns a function that cancels the flight.
 */
export function flyGoogle(map: GoogleMap, to: Target, { keepZoom = false, duration = 1300 }: Options = {}) {
  const from = map.getCenter()
  const z0 = map.getZoom()
  if (!from || z0 === undefined) {
    map.moveCamera({ center: { lat: to.lat, lng: to.lng }, zoom: to.zoom })
    return () => {}
  }
  const z1 = keepZoom ? Math.max(z0, to.zoom) : to.zoom
  const end = { lat: to.lat, lng: to.lng }
  const start = from.toJSON()
  // Distance in screens (a screen is ~4 tiles wide): far trips dip up to two zoom levels.
  const screens = Math.hypot(end.lat - start.lat, end.lng - start.lng) / ((360 / 2 ** z0) * 4)
  const dip = Math.min(2, Math.max(0, Math.log2(screens) + 1))

  let frame = 0
  const t0 = performance.now()
  const step = (now: number) => {
    const t = Math.min(1, (now - t0) / duration)
    const e = easeInOut(t)
    map.moveCamera({
      center: { lat: start.lat + (end.lat - start.lat) * e, lng: start.lng + (end.lng - start.lng) * e },
      zoom: z0 + (z1 - z0) * e - dip * Math.sin(Math.PI * t),
    })
    if (t < 1) frame = requestAnimationFrame(step)
  }
  frame = requestAnimationFrame(step)
  return () => cancelAnimationFrame(frame)
}
