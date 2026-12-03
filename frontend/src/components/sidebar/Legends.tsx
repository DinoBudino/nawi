import type { Branch, UnprofitableZone } from '../../api'
import { BRANCH_ROLES, branchRole, rgb, type BranchRole } from '../map/branches'
import { COLOR_SCALE, INCLUSION_LINE, SATURATED_FILL } from '../map/layers'
import { METRICS, type MapMetric } from '../map/metrics'

type Props = { metric: MapMetric; branches: Branch[]; unprofitable?: UnprofitableZone[] }

/** Map legends, always visible: the colour scale of the current layer and the branches. */
export function Legends({ metric, branches, unprofitable = [] }: Props) {
  const title = METRICS.find((m) => m.id === metric)?.legend
  // Only list the branch roles present on the map.
  const roles = (Object.keys(BRANCH_ROLES) as BranchRole[]).filter((role) =>
    branches.some((b) => branchRole(b) === role),
  )
  return (
    <section className="legends card" aria-label="Leyenda del mapa">
      <div className="group">
        <span className="sec">{title}</span>
        <div className="swatches">
          {COLOR_SCALE.map((c) => (
            <i key={c.join()} style={{ background: `rgb(${c.join(',')})` }} />
          ))}
        </div>
        <div className="between small">
          <span>baja</span>
          <span>alta</span>
        </div>
      </div>
      {unprofitable.length > 0 && (
        <div className="group">
          <span className="sec">Fuera del ranking</span>
          <ul className="legend-branches legend-zones">
            {unprofitable.some((z) => z.reason === 'saturated') && (
              <li title="La mayoría de su potencial ya tiene crédito (estimado)">
                <i style={{ background: `rgb(${SATURATED_FILL.join(',')})` }} />
                Mercado saturado
              </li>
            )}
            {unprofitable.some((z) => z.reason === 'inclusion') && (
              <li title="Brecha grande y cerca de una agencia, pero margen negativo: inclusión o crédito con apoyo">
                <i style={{ background: 'transparent', border: `2px dashed rgb(${INCLUSION_LINE.join(',')})` }} />
                Inclusión (margen negativo)
              </li>
            )}
          </ul>
        </div>
      )}
      {roles.length > 0 && (
        <div className="group">
          <span className="sec">Agencias</span>
          <ul className="legend-branches">
            {roles.map((role) => (
              <li key={role} title={BRANCH_ROLES[role].description}>
                <i style={{ background: rgb(BRANCH_ROLES[role].color) }} />
                {BRANCH_ROLES[role].label}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}
