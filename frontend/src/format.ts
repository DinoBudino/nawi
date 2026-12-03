import type { Zone } from './api'

const thousands = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 0 })

/** 92000 → "+S/ 92 k"; -18000 → "−S/ 18 k" */
export function formatMargin(soles: number): string {
  const sign = soles >= 0 ? '+' : '−'
  return `${sign}S/ ${thousands.format(Math.abs(soles) / 1000)} k`
}

export function formatNumber(value: number): string {
  return thousands.format(value)
}

export function formatMinutes(minutes: number | null): string {
  return minutes === null ? 'acceso s/d' : `~${Math.round(minutes)} min`
}

const CSV_COLUMNS: [keyof Zone, string][] = [
  ['name', 'zona'],
  ['district', 'distrito'],
  ['h3', 'h3'],
  ['minutes_to_branch', 'minutos_agencia'],
  ['gap', 'brecha_clientes'],
  ['annual_margin', 'margen_anual_soles'],
  ['potential_p10', 'potencial_p10'],
  ['potential_p50', 'potencial_p50'],
  ['potential_p90', 'potencial_p90'],
  ['priority', 'prioridad'],
  ['certainty', 'certeza'],
]

export function zonesToCsv(zones: Zone[], synthetic: boolean): string {
  const escape = (value: unknown) => {
    const text = value === null || value === undefined ? '' : String(value)
    return /[",\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text
  }
  const header = CSV_COLUMNS.map(([, label]) => label).join(',')
  const rows = zones.map((z) => CSV_COLUMNS.map(([key]) => escape(z[key])).join(','))
  const note = synthetic ? ['# Datos sintéticos: no representan resultados reales'] : []
  return [...note, header, ...rows].join('\n')
}

export function downloadText(filename: string, text: string, type = 'text/csv;charset=utf-8') {
  const url = URL.createObjectURL(new Blob(['﻿', text], { type }))
  const link = Object.assign(document.createElement('a'), { href: url, download: filename })
  link.click()
  URL.revokeObjectURL(url)
}
