import type { DriverFeature } from './types'

// User-facing (Spanish) labels for the model's explanation features.
export const DRIVER_LABELS: Record<DriverFeature, string> = {
  population_density: 'Densidad de población',
  unbanked_businesses: 'Negocios sin crédito formal',
  competitor_offices: 'Oficinas de la competencia',
  minutes_to_branch: 'Acceso desde la agencia',
  delinquency_rate: 'Mora de la zona',
  built_up_growth: 'Crecimiento urbano',
  income_per_capita: 'Ingreso por habitante',
  years_of_education: 'Años de educación',
  formal_businesses: 'Negocios formales (SUNAT)',
}

export const WEEKDAY_SHORT = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb']

// How each agent tool is shown in the chat.
export const TOOL_LABELS: Record<string, string> = {
  find_zones: 'buscar_zonas',
  explain_zone: 'explicar_zona',
  capture_plan: 'plan_captacion',
  locate_branch: 'ubicar_en_mapa',
  highlight_cells: 'resaltar_celdas',
  open_zone: 'abrir_ficha',
  set_view: 'ajustar_vista',
}
