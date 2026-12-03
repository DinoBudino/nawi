import type { Branch } from '../../api'

type Rgba = [number, number, number, number]

export type BranchRole = 'pilot' | 'control' | 'other'

/** Role in the pilot, its colour and how it is named to the user. */
export const BRANCH_ROLES: Record<BranchRole, { color: Rgba; label: string; description: string }> = {
  pilot: { color: [230, 0, 0, 255], label: 'Tienda piloto', description: 'usaría Ñawi en el piloto' },
  control: { color: [29, 29, 29, 255], label: 'Grupo de control', description: 'sigue trabajando como hoy, para comparar' },
  other: { color: [128, 128, 128, 255], label: 'Otra agencia', description: 'fuera del piloto' },
}

export function branchRole(branch: Branch): BranchRole {
  if (branch.is_pilot) return 'pilot'
  if (branch.is_control) return 'control'
  return 'other'
}

export const rgb = ([r, g, b]: Rgba) => `rgb(${r},${g},${b})`

/** Map pin and shop paths. The same mark is used on the map and in the legend. */
export const AGENCY_PIN_PATH =
  'M12 1.2C6.4 1.2 2 5.55 2 11.15c0 5.7 6.6 12.7 8.9 15.45a1.43 1.43 0 0 0 2.2 0C15.4 23.85 22 16.85 22 11.15 22 5.55 17.6 1.2 12 1.2Z'
export const AGENCY_SHOP_ROOF_PATH =
  'M7.85 6.75h8.3c.38 0 .73.22.91.57l2.13 4.18c.35.69-.15 1.51-.92 1.51H5.73c-.77 0-1.27-.82-.92-1.51l2.13-4.18c.18-.35.53-.57.91-.57Z'
export const AGENCY_SHOP_SEAMS_PATH = 'M9.2 8.75 8.6 11.5m6.2-2.75.6 2.75'
export const AGENCY_SHOP_AWNING_PATH =
  'M6.05 12.25c.65.55 1.35.55 2 0 .65.55 1.35.55 2 0 .65.55 1.35.55 2 0 .65.55 1.35.55 2 0 .65.55 1.35.55 2 0 .65.55 1.35.55 2 0'
export const AGENCY_SHOP_BASE_PATH = 'M6.9 13v4.5c0 .45.36.8.8.8h8.6c.44 0 .8-.35.8-.8V13'
export const AGENCY_SHOP_DOOR_PATH = 'M10.65 15.55h2.7v2.75h-2.7Z'

/** One map icon per role: a coloured pin with the white agency storefront. */
export function houseIconUrl(color: Rgba): string {
  const svg =
    `<svg xmlns="http://www.w3.org/2000/svg" width="96" height="112" viewBox="0 0 24 28">` +
    `<path d="${AGENCY_PIN_PATH}" fill="${rgb(color)}"/>` +
    `<g fill="none" stroke="#fff" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round">` +
    `<path d="${AGENCY_SHOP_BASE_PATH}"/><path d="${AGENCY_SHOP_ROOF_PATH}"/>` +
    `<path d="${AGENCY_SHOP_AWNING_PATH}"/><path d="${AGENCY_SHOP_SEAMS_PATH}" stroke-width=".8"/>` +
    `</g>` +
    `<path d="${AGENCY_SHOP_DOOR_PATH}" fill="#fff"/>` +
    `</svg>`
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`
}
