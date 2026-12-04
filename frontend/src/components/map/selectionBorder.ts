import { PathLayer } from '@deck.gl/layers'

const LAP_MS = 2800
const GRADIENT_STEPS = 16
type BorderPath = { path: [number, number][]; color: [number, number, number, number]; width: number }
export type AnimatedBorder = { id: string; ring: [number, number][]; color: [number, number, number, number]; width: number }

/** Colored segments travel around selected and hovered outlines without a fixed outline. */
export function animateBorders(borders: AnimatedBorder[], draw: (layers: PathLayer<BorderPath>[]) => void) {
  const started = performance.now()
  let frame = 0
  const prepared = borders.filter(({ ring }) => ring.length > 1).map((border) => {
    const edgeLengths = border.ring.map((from, index) => {
      const to = border.ring[(index + 1) % border.ring.length]
      const latitude = (from[1] + to[1]) * Math.PI / 360
      return Math.hypot((to[0] - from[0]) * Math.cos(latitude), to[1] - from[1])
    })
    return { ...border, edgeLengths, perimeter: edgeLengths.reduce((sum, edge) => sum + edge, 0) }
  }).filter(({ perimeter }) => perimeter > 0)
  const tick = (now: number) => {
    draw(prepared.map(({ id, ring, color, width, edgeLengths, perimeter }) => {
      const pointAt = (distance: number): [number, number] => {
        let remaining = ((distance % perimeter) + perimeter) % perimeter
        for (let i = 0; i < ring.length; i++) {
          if (remaining <= edgeLengths[i] || i === ring.length - 1) {
            const fraction = edgeLengths[i] ? remaining / edgeLengths[i] : 0
            const to = ring[(i + 1) % ring.length]
            return [ring[i][0] + (to[0] - ring[i][0]) * fraction, ring[i][1] + (to[1] - ring[i][1]) * fraction]
          }
          remaining -= edgeLengths[i]
        }
        return ring[0]
      }
      const pathBetween = (from: number, to: number): [number, number][] => {
        const path = [pointAt(from)]
        let distance = 0
        for (let i = 0; i < ring.length * 2; i++) {
          distance += edgeLengths[i % ring.length]
          if (distance > from && distance < to) path.push(ring[(i + 1) % ring.length])
          if (distance >= to) break
        }
        path.push(pointAt(to))
        return path
      }
      const start = ((Math.max(0, now - started) % LAP_MS) / LAP_MS) * perimeter
      const length = perimeter * 0.2
      const gradient: BorderPath[] = Array.from({ length: GRADIENT_STEPS }, (_, step) => {
        const progress = (step + 1) / GRADIENT_STEPS
        const shade = 0.65 + 0.35 * progress
        return {
          path: pathBetween(start + length * step / GRADIENT_STEPS, start + length * progress),
          color: [Math.round(color[0] * shade), Math.round(color[1] * shade), Math.round(color[2] * shade), Math.round(50 + 205 * progress)],
          width,
        }
      })
      return new PathLayer<BorderPath>({
        id, data: gradient,
        getPath: (item) => item.path,
        getColor: (item) => item.color,
        getWidth: (item) => item.width,
        widthUnits: 'pixels', jointRounded: true, pickable: false,
      })
    }))
    frame = requestAnimationFrame(tick)
  }
  tick(started)
  return () => cancelAnimationFrame(frame)
}
