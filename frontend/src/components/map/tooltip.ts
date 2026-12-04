import type { PickingInfo } from '@deck.gl/core'
import type { Branch, UnprofitableZone, Zone } from '../../api'
import { formatMargin, formatNumber } from '../../format'
import { BRANCH_ROLES, branchRole } from './branches'
import { groupTooltip } from './groups'

const escapeHtml = (text: string) =>
  text.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`)

const tip = (html: string) => ({ html, className: 'map-tip', style: { background: 'none', padding: '0' } })

/** Hover tooltip for zones and branches (deck.gl `getTooltip`). */
export function zoneTooltip(info: PickingInfo) {
  const { object, layer } = info
  if (!object) return null
  if (layer?.id === 'group-cells') return groupTooltip(info)
  if (layer?.id === 'zones') {
    const zone = object as Zone
    // Business figures, not internal scores (the priority is shown by the colour and the rank).
    return tip(
      `<b>${escapeHtml(zone.name)}</b>Brecha ~${formatNumber(zone.gap)} clientes · ${formatMargin(zone.annual_margin)}/año<br>Clic para ver la ficha`,
    )
  }
  if (layer?.id === 'unprofitable') {
    const zone = object as UnprofitableZone
    const why =
      zone.reason === 'saturated'
        ? `Mercado saturado: ~${formatNumber(zone.served)} ya tienen crédito, para un potencial de ~${formatNumber(zone.potential_p50)}`
        : `Brecha ~${formatNumber(zone.gap)} clientes, pero margen negativo (${formatMargin(zone.annual_margin)}/año): candidata para inclusión`
    return tip(`<b>${escapeHtml(zone.name)}</b>${why}<br>No entra al ranking · clic para ver la ficha`)
  }
  if (layer?.id === 'branches') {
    const role = BRANCH_ROLES[branchRole(object as Branch)]
    return tip(`<b>${escapeHtml((object as Branch).name)}</b>${role.label}: ${role.description}`)
  }
  return null
}
