import { DRIVER_LABELS, type ZoneDetail } from './api'
import { certaintyLabel } from './filters'
import { formatMargin, formatMinutes, formatNumber } from './format'

/** At most this many sheets per download: each one needs a request for its details. */
export const MAX_FICHAS = 10

const escape = (text: string) =>
  text.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]!)

function sheet(z: ZoneDetail, rank: number | null): string {
  const drivers = [...z.drivers]
    .sort((a, b) => Math.abs(b.contribution) - Math.abs(a.contribution))
    .slice(0, 4)
    .map(
      (d) =>
        `<li>${escape(DRIVER_LABELS[d.feature])} <span>${d.contribution > 0 ? 'sube' : 'baja'} la prioridad</span></li>`,
    )
    .join('')
  const actions = z.capture_actions
    .map((a) => `<li>${escape(a)} <span>· ${escape(z.action_reasons[a] ?? '')}</span></li>`)
    .join('')
  const products = z.suggested_products
    .map((p) => `<li>${escape(p)} <span>· ${escape(z.product_reasons[p] ?? '')}</span></li>`)
    .join('')
  return `
  <section class="sheet">
    <p class="eyebrow">Ficha de zona${rank ? ` · puesto ${rank} del ranking` : ''}</p>
    <h1>${escape(z.name)}</h1>
    <p class="sub">${escape(z.district)} · ${formatMinutes(z.minutes_to_branch)} de la agencia</p>
    <div class="kpis">
      <div><small>Brecha</small><b>~${formatNumber(z.gap)}</b><em>clientes no atendidos</em></div>
      <div><small>Margen ajustado</small><b>${formatMargin(z.annual_margin)}</b><em>por año</em></div>
      <div><small>Potencial</small><b>~${formatNumber(z.potential_p50)}</b><em>rango ${formatNumber(z.potential_p10)}–${formatNumber(z.potential_p90)} · certeza ${certaintyLabel(z.certainty).toLowerCase()}</em></div>
    </div>
    <table>
      <tr><td>Ya atendidos (estimado)</td><td>${formatNumber(z.served)}</td></tr>
      <tr><td>Población</td><td>${z.population === null ? 's/d' : formatNumber(z.population)}</td></tr>
      <tr><td>Negocios</td><td>${z.businesses === null ? 's/d' : formatNumber(z.businesses)}</td></tr>
      <tr><td>Competencia a 1 km</td><td>${z.competitors ?? 's/d'} bancos/cajeros</td></tr>
    </table>
    <h2>Por qué tiene esta prioridad</h2><ul>${drivers}</ul>
    <h2>Productos sugeridos · catálogo de la Caja</h2><ul>${products}</ul>
    ${actions ? `<h2>Acciones de captación · catálogo de la Caja</h2><ol>${actions}</ol>` : ''}
    <p class="rule">Productos y acciones salen de los criterios del catálogo de la Caja, no del modelo.</p>
  </section>`
}

const STYLE = `
  body { font-family: Archivo, system-ui, sans-serif; color: #1c1b1a; margin: 0; background: #ebe6de; }
  .bar { position: sticky; top: 0; display: flex; gap: 12px; align-items: center; padding: 12px 24px; background: #1c1b1a; color: #fff; font-size: 14px; }
  .bar button { margin-left: auto; background: #d62a20; color: #fff; border: 0; border-radius: 8px; padding: 9px 16px; font: 600 14px inherit; cursor: pointer; }
  .sheet { background: #fff; max-width: 720px; margin: 24px auto; padding: 36px 44px; border-radius: 8px; break-after: page; }
  .eyebrow { font: 500 11px ui-monospace, monospace; letter-spacing: .08em; text-transform: uppercase; color: #6b655c; margin: 0; }
  h1 { margin: 4px 0; font-size: 26px; } .sub { margin: 0 0 18px; color: #6b655c; }
  .kpis { display: flex; gap: 10px; margin-bottom: 16px; } .kpis div { flex: 1; background: #f6f1e9; border-radius: 8px; padding: 10px 12px; }
  .kpis small, .kpis em { display: block; font-size: 11px; color: #6b655c; font-style: normal; } .kpis b { font-size: 19px; }
  table { width: 100%; border-collapse: collapse; font-size: 13px; } td { padding: 5px 0; border-top: 1px solid #e2dacd; } td + td { text-align: right; font-weight: 600; }
  h2 { font-size: 13px; text-transform: uppercase; letter-spacing: .06em; color: #6b655c; margin: 18px 0 6px; }
  ul, ol { margin: 0; padding-left: 20px; font-size: 14px; line-height: 1.6; } li span { color: #6b655c; font-size: 12px; }
  p { font-size: 14px; } .rule { font-size: 11px; color: #6b655c; } .foot { max-width: 720px; margin: 0 auto 24px; font-size: 11px; color: #6b655c; }
  @media print { body { background: #fff; } .bar { display: none; } .sheet { margin: 0; padding: 0 8px; border-radius: 0; } }
`

type FichasOptions = { title: string; ranks?: Map<string, number>; note?: string }

/** The printable page: one sheet per zone and a button that saves them as PDF. */
export function fichasHtml(zones: ZoneDetail[], options: FichasOptions): string {
  const sheets = zones.map((z) => sheet(z, options.ranks?.get(z.h3) ?? null)).join('')
  return `<!doctype html><html lang="es"><head><meta charset="utf-8">
    <title>${escape(options.title)}</title><style>${STYLE}</style></head><body>
    <div class="bar"><b>${escape(options.title)}</b><span>${zones.length} ficha(s)</span>
      <button onclick="window.print()">Guardar como PDF</button></div>
    ${sheets}
    <p class="foot">Ñawi · estimaciones del modelo con datos públicos (INEI, SBS, SUNAT, OSM). ${escape(options.note ?? '')}</p>
    </body></html>`
}

/**
 * Open printable zone sheets in a new tab; its button saves them as PDF (browser print).
 * The tab opens before loading so the browser does not block it as a pop-up.
 */
export async function openFichas(
  h3s: string[],
  load: (h3: string) => Promise<ZoneDetail>,
  options: FichasOptions,
): Promise<void> {
  const tab = window.open('', '_blank')
  if (!tab) return
  tab.document.title = options.title
  tab.document.body.innerHTML = '<p style="font-family:system-ui;padding:24px">Preparando fichas…</p>'
  try {
    const zones = await Promise.all(h3s.slice(0, MAX_FICHAS).map(load))
    const html = fichasHtml(zones, options)
    // A real (blob) address: the tab can be reloaded, printed and shared like a page.
    tab.location.replace(URL.createObjectURL(new Blob([html], { type: 'text/html;charset=utf-8' })))
  } catch {
    tab.document.body.innerHTML = '<p style="font-family:system-ui;padding:24px">No se pudieron cargar las fichas. ¿Está corriendo la API?</p>'
  }
}
