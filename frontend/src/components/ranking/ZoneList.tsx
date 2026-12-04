import { useEffect, useRef, useState, type UIEvent } from 'react'
import { api, type RankingPageQuery, type Zone, type ZonesSummary } from '../../api'
import { formatMargin, formatMinutes, formatNumber } from '../../format'
import { TableIcon } from '../icons'
import { LoadingState } from '../../views/LoadingState'

const PAGE_SIZE = 25

type Props = {
  zones: Zone[]
  summary: ZonesSummary | null
  selected: string | null
  error: string
  query: RankingPageQuery
  onSelect: (h3: string) => void
  onOpenTable: () => void
}

/** Scrollable ranking; the full, sortable table opens in a modal. */
export function ZoneList({ zones, summary, selected, error, query, onSelect, onOpenTable }: Props) {
  const [items, setItems] = useState<Zone[]>([])
  const [total, setTotal] = useState<number | null>(null)
  const [offset, setOffset] = useState(0)
  const [retry, setRetry] = useState(0)
  const [loading, setLoading] = useState(true)
  const [pageError, setPageError] = useState(false)
  const requesting = useRef(true)
  const queryKey = JSON.stringify(query)
  const maxGap = Math.max(1, ...zones.map((z) => z.gap))

  useEffect(() => {
    let cancelled = false
    requesting.current = true
    api.ranking({ ...(JSON.parse(queryKey) as RankingPageQuery), offset, page_size: PAGE_SIZE })
      .then((page) => {
        if (cancelled) return
        setItems((previous) => offset === 0 ? page.zones : [...previous, ...page.zones])
        setTotal(page.total)
      })
      .catch(() => {
        if (!cancelled) setPageError(true)
      })
      .finally(() => {
        if (cancelled) return
        requesting.current = false
        setLoading(false)
      })
    return () => { cancelled = true }
  }, [queryKey, offset, retry])

  const loadMore = (event: UIEvent<HTMLOListElement>) => {
    const list = event.currentTarget
    if (requesting.current || pageError || total === null || items.length >= total) return
    if (list.scrollTop + list.clientHeight < list.scrollHeight - 120) return
    requesting.current = true
    setLoading(true)
    setOffset(items.length)
  }

  return (
    <div className="zones">
      {error && <p className="error">{error}</p>}
      {!error && !loading && total === 0 && summary && (
        <p className="small empty">Ninguna zona cumple los filtros. Prueba ampliar la distancia.</p>
      )}
      <ol className="list" onScroll={loadMore}>
        {items.map((z, i) => (
          <li key={z.h3}>
            <button className={`item ${z.h3 === selected ? 'sel' : ''}`} onClick={() => onSelect(z.h3)}>
              <span className="pos">{i + 1}</span>
              <span className="grow">
                <span className="zn">{z.name}</span>
                <span className="zd">
                  {z.district} · {formatMinutes(z.minutes_to_branch)}
                </span>
              </span>
              <span className="num">
                <b>
                  {formatNumber(z.gap)} <small>clientes</small>
                </b>
                <span>{formatMargin(z.annual_margin)}/año</span>
              </span>
              <span className="gapbar" aria-hidden>
                <i style={{ width: `${(z.gap / maxGap) * 100}%` }} />
              </span>
            </button>
          </li>
        ))}
        {loading && <li className="ranking-status"><LoadingState compact label="Cargando zonas…" /></li>}
        {pageError && (
          <li className="ranking-status">
            <button className="btn ghost" onClick={() => {
              requesting.current = true
              setLoading(true)
              setPageError(false)
              setRetry((value) => value + 1)
            }}>Error al cargar. Reintentar</button>
          </li>
        )}
      </ol>
      {zones.length > 0 && (
        <button className="btn ghost table-btn" onClick={onOpenTable}>
          <TableIcon size={15} /> Ver tabla completa · {zones.length} zonas
        </button>
      )}
    </div>
  )
}
