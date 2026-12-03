import type { Branch } from '../../api'

type Rgba = [number, number, number, number]

export type BranchRole = 'pilot' | 'control' | 'other'

/** Role in the pilot, its colour and how it is named to the user. */
export const BRANCH_ROLES: Record<BranchRole, { color: Rgba; label: string; description: string }> = {
  pilot: { color: [214, 42, 32, 255], label: 'Tienda piloto', description: 'usaría Ñawi en el piloto' },
  control: { color: [28, 27, 26, 255], label: 'Grupo de control', description: 'sigue trabajando como hoy, para comparar' },
  other: { color: [150, 144, 135, 255], label: 'Otra agencia', description: 'fuera del piloto' },
}

export function branchRole(branch: Branch): BranchRole {
  if (branch.is_pilot) return 'pilot'
  if (branch.is_control) return 'control'
  return 'other'
}

export const rgb = ([r, g, b]: Rgba) => `rgb(${r},${g},${b})`

/** The agency house, on a 24 px grid. The same shape is used on the map and in the legend. */
export const HOUSE_PATH = 'M12 2.8 1.8 11.6h2.9V21h5.4v-6h3.8v6h5.4v-9.4h2.9Z'

/** One map icon per role: a house in the role colour with a white edge so it reads over any map. */
export function houseIconUrl(color: Rgba): string {
  const svg =
    `<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 24 24">` +
    `<path d="${HOUSE_PATH}" fill="${rgb(color)}" stroke="#fff" stroke-width="1.7" stroke-linejoin="round" paint-order="stroke"/></svg>`
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`
}
