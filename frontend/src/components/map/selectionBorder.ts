import { PathLayer } from '@deck.gl/layers'

const LAP_MS = 2800
const FRAME_MS = 1000 / 24

/** A short highlight travels around the selected zone's outline without rebuilding the other map layers. */
export function animateSelectionBorder(
  ring: [number, number][],
  dark: boolean,
  draw: (layer: PathLayer<{ path: [number, number][] }>) => void,
) {
  const corner = (i: number) => ring[((i % ring.length) + ring.length) % ring.length] // never negative
  const pointAt = (position: number): [number, number] => {
    const index = Math.floor(position)
    const fraction = position - index
    const from = corner(index)
    const to = corner(index + 1)
    return [from[0] + (to[0] - from[0]) * fraction, from[1] + (to[1] - from[1]) * fraction]
  }
  const started = performance.now()
  let frame = 0
  let lastDraw = -Infinity

  const tick = (now: number) => {
    if (now - lastDraw >= FRAME_MS) {
      // A frame's timestamp is when the frame began, which can be just before `started`.
      const elapsed = Math.max(0, now - started)
      const start = ((elapsed % LAP_MS) / LAP_MS) * ring.length
      const end = start + 0.85
      const path = [pointAt(start)]
      for (let edge = Math.floor(start) + 1; edge < end; edge++) path.push(pointAt(edge))
      path.push(pointAt(end))
      draw(new PathLayer<{ path: [number, number][] }>({
        id: 'selected-border-sweep',
        data: [{ path }],
        getPath: (item) => item.path,
        getColor: dark ? [255, 255, 255, 235] : [214, 42, 32, 235],
        getWidth: 3,
        widthUnits: 'pixels',
        capRounded: true,
        jointRounded: true,
        pickable: false,
      }))
      lastDraw = now
    }
    frame = requestAnimationFrame(tick)
  }
  frame = requestAnimationFrame(tick)
  return () => cancelAnimationFrame(frame)
}
