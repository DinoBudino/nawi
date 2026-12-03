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
