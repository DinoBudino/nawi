import type { ToolCall } from '../../api'
import { formatSeconds, formatToolCall } from './format'

type Props = { calls: ToolCall[]; elapsedMs?: number; running?: boolean }

export function ToolCalls({ calls, elapsedMs, running }: Props) {
  const header = running
    ? 'Usando herramientas…'
    : `✓ Usó ${calls.length} ${calls.length === 1 ? 'herramienta' : 'herramientas'} · ${formatSeconds(elapsedMs ?? 0)}`
  return (
    <div className="tools">
      <div className="h">{header}</div>
      {calls.map((call, i) => (
        <div key={i} className="c">
          <i>✓</i>
          {formatToolCall(call)}
        </div>
      ))}
      {running && (
        <div className="c run">
          <i>◌</i>consultando…
        </div>
      )}
    </div>
  )
}
