import { useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import type { Zone } from '../../api'
import { certaintyLabel } from '../../filters'
import { formatMargin, formatMinutes, formatNumber } from '../../format'
import { normalize } from '../../text'
import { CloseIcon, FileCsvIcon } from '../icons'

type SortKey = 'priority' | 'name' | 'minutes' | 'gap' | 'margin' | 'certainty' | 'competitors'

const COLUMNS: { key: SortKey; label: string; numeric: boolean }[] = [
  { key: 'priority', label: '#', numeric: true },
  { key: 'name', label: 'Zona', numeric: false },
  { key: 'minutes', label: 'Acceso', numeric: true },
  { key: 'gap', label: 'Brecha', numeric: true },
  { key: 'margin', label: 'Margen/año', numeric: true },
  { key: 'certainty', label: 'Certeza', numeric: true },
  { key: 'competitors', label: 'Competencia', numeric: true },
]

const VALUE: Record<SortKey, (z: Zone) => number | string> = {
  priority: (z) => z.priority,
  name: (z) => z.name,
  minutes: (z) => z.minutes_to_branch ?? Infinity,
  gap: (z) => z.gap,
  margin: (z) => z.annual_margin,
  certainty: (z) => z.certainty,
  competitors: (z) => z.competitors ?? 0,
}

// Natural first direction: best first (more gap, margin, certainty; less time, competition).
const ASCENDING_FIRST: SortKey[] = ['name', 'minutes', 'competitors']

type Props = {
  zones: Zone[]
  selected: string | null
  onSelect: (h3: string) => void
  onClose: () => void
  onExport: () => void
}

/** Every zone in the current filters, sortable and searchable. Opening a row shows it on the map. */
export function ZonesTable({ zones, selected, onSelect, onClose, onExport }: Props) {
  const [sort, setSort] = useState<{ key: SortKey; asc: boolean }>({ key: 'priority', asc: false })
  const [search, setSearch] = useState('')
  const input = useRef<HTMLInputElement>(null)
  useEffect(() => input.current?.focus(), [])
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      e.stopImmediatePropagation() // closes only the table, not the zone card behind it
      onClose()
    }
    window.addEventListener('keydown', onKey, true)
    return () => window.removeEventListener('keydown', onKey, true)
  }, [onClose])

  // Rank by priority, whatever the table is sorted by.
  const rank = useMemo(() => new Map(zones.map((z, i) => [z.h3, i + 1])), [zones])
  const rows = useMemo(() => {
    const wanted = normalize(search)
    const found = zones.filter((z) => !wanted || normalize(`${z.name} ${z.district}`).includes(wanted))
    const get = VALUE[sort.key]
    return [...found].sort((a, b) => {
      const x = get(a)
      const y = get(b)
      const order = typeof x === 'string' ? x.localeCompare(String(y)) : x - (y as number)
      return sort.asc ? order : -order
    })
  }, [zones, search, sort])

  const sortBy = (key: SortKey) =>
    setSort((s) => (s.key === key ? { key, asc: !s.asc } : { key, asc: ASCENDING_FIRST.includes(key) }))

  // In <body>: inside the map's cards the modal would sit under the filter bar.
  return createPortal(
    <div className="backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal card" role="dialog" aria-modal="true" aria-label="Tabla de zonas priorizadas">
        <header className="between">
          <div>
            <span className="sec">Zonas priorizadas</span>
            <h2>{zones.length} zonas en los filtros actuales</h2>
          </div>
          <button className="icon-btn close-modal" onClick={onClose} aria-label="Cerrar tabla" title="Cerrar (Esc)">
            <CloseIcon size={18} />
          </button>
        </header>
        <div className="row">
          <input
            ref={input}
            className="search grow"
            placeholder="Buscar zona o distrito…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <button className="btn ghost" onClick={onExport}>
            <FileCsvIcon size={16} /> Exportar CSV
          </button>
        </div>
        <div className="table-wrap">
          <table className="ztable">
            <thead>
              <tr>
                {COLUMNS.map((c) => (
                  <th key={c.key} className={c.numeric ? 'n' : ''} aria-sort={sort.key === c.key ? (sort.asc ? 'ascending' : 'descending') : 'none'}>
                    <button onClick={() => sortBy(c.key)}>
                      {c.label}
                      <span className="arrow">{sort.key === c.key ? (sort.asc ? '↑' : '↓') : ''}</span>
                    </button>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((z) => (
                <tr
                  key={z.h3}
                  className={z.h3 === selected ? 'sel' : ''}
                  onClick={() => onSelect(z.h3)}
                  tabIndex={0}
                  onKeyDown={(e) => e.key === 'Enter' && onSelect(z.h3)}
                >
                  <td className="n mono">{rank.get(z.h3)}</td>
                  <td>
                    <b>{z.name}</b>
                    <span className="zd">{z.district}</span>
                  </td>
                  <td className="n">{formatMinutes(z.minutes_to_branch)}</td>
                  <td className="n mono">{formatNumber(z.gap)}</td>
                  <td className="n mono">{formatMargin(z.annual_margin)}</td>
                  <td className="n">
                    <span className={`level ${certaintyLabel(z.certainty).toLowerCase()}`}>{certaintyLabel(z.certainty)}</span>
                  </td>
                  <td className="n">{z.competitors === null ? 's/d' : z.competitors === 0 ? 'Ninguna' : z.competitors}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {rows.length === 0 && <p className="small empty">Ninguna zona coincide con «{search}».</p>}
        </div>
        <span className="small">Clic en una fila para verla en el mapa. Brecha en clientes; competencia: bancos y cajeros a 1 km.</span>
      </div>
    </div>,
    document.body,
  )
}
