import type { Branch, UnprofitableZone } from '../../api'
import {
  AGENCY_PIN_PATH,
  AGENCY_SHOP_AWNING_PATH,
  AGENCY_SHOP_BASE_PATH,
  AGENCY_SHOP_DOOR_PATH,
  AGENCY_SHOP_ROOF_PATH,
  AGENCY_SHOP_SEAMS_PATH,
  BRANCH_ROLES,
  branchRole,
  rgb,
  type BranchRole,
} from './branches'
import { COLOR_SCALE, INCLUSION_LINE, SATURATED_FILL } from './layers'
import { METRICS, type MapMetric } from './metrics'

type Props = {
  metric: MapMetric
  branches: Branch[]
  unprofitable?: UnprofitableZone[]
  /** EXPERIMENT: with a grouping on, the colours are each group's total gap. */
  grouped?: boolean
}

/** Map legends, always visible: the colour scale of the current layer and the branches. */
export function Legends({ metric, branches, unprofitable = [], grouped = false }: Props) {
  const title = grouped ? 'Brecha total del grupo' : METRICS.find((m) => m.id === metric)?.legend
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
          <span>{grouped ? 'menor' : 'baja'}</span>
          <span>{grouped ? 'mayor' : 'alta'}</span>
        </div>
      </div>
      {unprofitable.length > 0 && (
        <div className="group">
          <span className="sec">Fuera del ranking</span>
          <ul className="legend-branches legend-zones">
            {unprofitable.some((z) => z.reason === 'saturated') && (
              <li title="La mayoría de su potencial ya tiene crédito">
                <i style={{ background: `rgb(${SATURATED_FILL.join(',')})` }} />
                Mercado saturado
              </li>
            )}
            {unprofitable.some((z) => z.reason === 'inclusion') && (
              <li title="Brecha grande y cerca de una tienda, pero margen negativo: inclusión o crédito con apoyo">
                <i style={{ background: 'transparent', border: `2px dashed rgb(${INCLUSION_LINE.join(',')})` }} />
                Inclusión (margen negativo)
              </li>
            )}
          </ul>
        </div>
      )}
      {roles.length > 0 && (
        <div className="group">
          <span className="sec">Tiendas</span>
          <ul className="legend-branches">
            {roles.map((role) => (
              <li key={role} title={BRANCH_ROLES[role].description}>
                <svg className="house" width="18" height="21" viewBox="0 0 24 28" aria-hidden>
                  <path
                    d={AGENCY_PIN_PATH}
                    fill={rgb(BRANCH_ROLES[role].color)}
                  />
                  <g fill="none" stroke="#fff" strokeWidth="1.35" strokeLinecap="round" strokeLinejoin="round">
                    <path d={AGENCY_SHOP_BASE_PATH} />
                    <path d={AGENCY_SHOP_ROOF_PATH} />
                    <path d={AGENCY_SHOP_AWNING_PATH} />
                    <path d={AGENCY_SHOP_SEAMS_PATH} strokeWidth=".8" />
                  </g>
                  <path d={AGENCY_SHOP_DOOR_PATH} fill="#fff" />
                </svg>
                {BRANCH_ROLES[role].label}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}
