import { lazy, Suspense, useState, type ReactNode } from 'react'
import type { ZonesSummary } from '../../api'
import { GOOGLE_MAPS_ID, GOOGLE_MAPS_KEY } from './config'
import type { LayerOptions } from './layers'
import { MapSummary } from './MapSummary'
import { OpenBaseMap } from './OpenBaseMap'

// Loaded only when a Google key is configured, so it stays out of the default bundle.
const GoogleBaseMap = lazy(() => import('./GoogleBaseMap').then((m) => ({ default: m.GoogleBaseMap })))

type Props = LayerOptions & {
  summary: ZonesSummary | null
  /** Cards along the top left (ranking, search); the summary sits at the right of the same row. */
  toolbar?: ReactNode
  children?: ReactNode
}

/** Base map + zone layers, with overlays (legend, summary, and whatever `children` adds). */
export function MapView({ summary, toolbar, children, ...props }: Props) {
  // EXPERIMENT (grouping): the hexagon under the cursor, outlined inside its group.
  const [hoveredCell, setHoveredCell] = useState<string | null>(null)
  const layers = { ...props, hoveredCell, onHoverCell: setHoveredCell }
  return (
    <div className="map">
      {GOOGLE_MAPS_KEY && GOOGLE_MAPS_ID ? (
        <Suspense fallback={null}>
          <GoogleBaseMap apiKey={GOOGLE_MAPS_KEY} mapId={GOOGLE_MAPS_ID} {...layers} />
        </Suspense>
      ) : (
        <OpenBaseMap {...layers} />
      )}
      <div className="map-top">
        {toolbar}
        <span className="map-top-gap" />
        {summary && <MapSummary summary={summary} />}
      </div>
      {children}
    </div>
  )
}
