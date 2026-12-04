import { useState } from 'react'
import type { RankingPageQuery, Zone, ZonesSummary } from '../../api'
import { ChevronIcon, ListIcon } from '../icons'
import { ZoneList } from './ZoneList'
import { ZonesTable } from './ZonesTable'
import { ModalPresence } from '../../views/ModalPresence'

type Props = {
  zones: Zone[]
  summary: ZonesSummary | null
  selected: string | null
  error: string
  query: RankingPageQuery
  onSelect: (h3: string) => void
  onExportCsv: () => void
}

/** The ranking as a card over the map's top left; it folds away to leave the map clear. */
export function RankingPanel({ zones, summary, selected, error, query, onSelect, onExportCsv }: Props) {
  const [open, setOpen] = useState(true)
  const [tableOpen, setTableOpen] = useState(false)

  // The modal is a sibling, not a child: inside the card it would sit under the filter bar.
  return (
    <>
      <section className={`card ranking ${open ? 'open' : ''}`} aria-label="Ranking de zonas">
        <button className="ranking-head" onClick={() => setOpen(!open)} aria-expanded={open}>
          <ListIcon size={16} />
          <span className="sec">Ranking de zonas</span>
          {summary && (
            <span
              className="small count"
              title={`${summary.profitable} zonas rentables de ${summary.evaluated} evaluadas`}
            >
              {zones.length} de {summary.profitable}
            </span>
          )}
          <span className="chev">
            <ChevronIcon size={15} />
          </span>
        </button>
        <div className="ranking-body" aria-hidden={!open}>
          <div className="ranking-body-clip">
            <ZoneList
              key={JSON.stringify(query)}
              zones={zones}
              summary={summary}
              selected={selected}
              error={error}
              query={query}
              onSelect={onSelect}
              onOpenTable={() => setTableOpen(true)}
            />
          </div>
        </div>
      </section>
      <ModalPresence open={tableOpen}>
        {tableOpen && (
          <ZonesTable
            zones={zones}
            selected={selected}
            onSelect={(h3) => {
              onSelect(h3)
              setTableOpen(false)
            }}
            onClose={() => setTableOpen(false)}
            onExport={onExportCsv}
          />
        )}
      </ModalPresence>
    </>
  )
}
