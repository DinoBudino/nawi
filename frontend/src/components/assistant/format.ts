import { TOOL_LABELS, type ToolCall } from '../../api'

/** `find_zones({max_minutes: 15, limit: 6})` → `buscar_zonas(max_minutes=15, limit=6)` */
export function formatToolCall({ name, arguments: args }: ToolCall): string {
  const parts = Object.entries(args)
    .filter(([, value]) => value !== null && value !== undefined)
    .map(([key, value]) => {
      if (Array.isArray(value)) return `n=${value.length}`
      if (typeof value === 'string') return `${key}="${value.length > 18 ? `${value.slice(0, 15)}…` : value}"`
      return `${key}=${String(value)}`
    })
  return `${TOOL_LABELS[name] ?? name}(${parts.join(', ')})`
}

export function formatSeconds(ms: number): string {
  return ms < 1000 ? `${Math.max(1, Math.round(ms))} ms` : `${(ms / 1000).toFixed(1)} s`
}
