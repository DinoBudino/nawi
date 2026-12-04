import type { AccountingStatus, ActivityResult, Channel } from '../api'

export const STATUS_LABELS: Record<AccountingStatus, string> = {
  vigente: 'Vigente',
  vencido: 'Vencido',
  judicial: 'Judicial',
  refinanciado: 'Refinanciado',
  cancelado: 'Cancelado',
}
export const STATUS_CLASS: Record<AccountingStatus, string> = {
  vigente: 'alta',
  refinanciado: 'media',
  vencido: 'baja',
  judicial: 'baja',
  cancelado: 'neutral',
}
export const RESULT_LABELS: Record<ActivityResult, string> = {
  contactado: 'Contactado',
  no_contesta: 'No contesta',
  interesado: 'Interesado',
  solicitud: 'Solicitud',
  desembolsado: 'Desembolsado',
  rechazado: 'Rechazado',
}
/** Traffic light: green moves the sale forward, amber is first contact, red is a miss. */
export const RESULT_CLASS: Record<ActivityResult, string> = {
  desembolsado: 'alta',
  solicitud: 'alta',
  interesado: 'alta',
  contactado: 'media',
  no_contesta: 'baja',
  rechazado: 'baja',
}
export const CHANNEL_LABELS: Record<Channel, string> = { visita: 'Visita', llamada: 'Llamada', whatsapp: 'WhatsApp' }
export const RATING_CLASS: Record<string, string> = {
  Normal: 'alta',
  CPP: 'media',
  Deficiente: 'baja',
  Dudoso: 'baja',
  Pérdida: 'baja',
}

const soles = new Intl.NumberFormat('es-PE', {
  style: 'currency',
  currency: 'PEN',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})
export const formatSoles = (n: number) => soles.format(n)
export const formatPct = (n: number) => `${Math.round(n * 100)} %`
export function formatDate(iso: string | null): string {
  if (!iso) return '—'
  const [y, m, d] = iso.slice(0, 10).split('-')
  return `${d}/${m}/${y}`
}
export function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString('es-PE', { dateStyle: 'short', timeStyle: 'short' })
}

/** Escape a value for CSV (semicolon-separated, as Excel in Spanish expects). */
export function csvRow(values: (string | number | null)[]): string {
  return values
    .map((v) => {
      const text = v === null ? '' : String(v)
      return /[;"\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text
    })
    .join(';')
}
