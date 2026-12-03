import { PathLayer } from '@deck.gl/layers'
import { cellToBoundary } from 'h3-js'

const LAP_MS = 2800
const GRADIENT_STEPS = 16
type BorderPath = { path: [number, number][]; color: [number, number, number, number]; width: number }

/** A colored segment travels around the selected cell without a fixed outline. */
export function animateSelectionBorder(
  h3: string,
  color: [number, number, number, number],
  draw: (layer: PathLayer<BorderPath>) => void,
) {
  const ring = cellToBoundary(h3, true)
  const pointAt = (position: number): [number, number] => {
    const index = Math.floor(position)
    const fraction = position - index
    const edge = ((index % ring.length) + ring.length) % ring.length
    const from = ring[edge]
    const to = ring[(edge + 1) % ring.length]
    return [from[0] + (to[0] - from[0]) * fraction, from[1] + (to[1] - from[1]) * fraction]
  }
  const started = performance.now()
  let frame = 0
  const pathBetween = (from: number, to: number): [number, number][] => {
    const path = [pointAt(from)]
    for (let edge = Math.floor(from) + 1; edge < to; edge++) path.push(pointAt(edge))
    path.push(pointAt(to))
    return path
  }

  const tick = (now: number) => {
    const start = ((Math.max(0, now - started) % LAP_MS) / LAP_MS) * ring.length
    const length = 1.2
    const gradient: BorderPath[] = Array.from({ length: GRADIENT_STEPS }, (_, step) => {
      const from = start + (length * step) / GRADIENT_STEPS
      const to = start + (length * (step + 1)) / GRADIENT_STEPS
      const progress = (step + 1) / GRADIENT_STEPS
      const shade = 0.65 + 0.35 * progress
      return {
        path: pathBetween(from, to),
        color: [
          Math.round(color[0] * shade),
          Math.round(color[1] * shade),
          Math.round(color[2] * shade),
          Math.round(50 + 205 * progress),
        ],
        width: 5,
      }
    })
    draw(new PathLayer<BorderPath>({
      id: 'selected-border-sweep',
      data: gradient,
      getPath: (item) => item.path,
      getColor: (item) => item.color,
      getWidth: (item) => item.width,
      widthUnits: 'pixels',
      jointRounded: true,
      pickable: false,
    }))
    frame = requestAnimationFrame(tick)
  }
  tick(started)
  return () => cancelAnimationFrame(frame)
}
