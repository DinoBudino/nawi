import { lazy, Suspense, type ReactNode } from 'react'
import type { ZonesSummary } from '../../api'
import { GOOGLE_MAPS_ID, GOOGLE_MAPS_KEY } from './config'
import type { LayerOptions } from './layers'
import { MapSummary } from './MapSummary'
import { OpenBaseMap } from './OpenBaseMap'

// Loaded only when a Google key is configured, so it stays out of the default bundle.
const GoogleBaseMap = lazy(() => import('./GoogleBaseMap').then((m) => ({ default: m.GoogleBaseMap })))

type Props = LayerOptions & { summary: ZonesSummary | null; children?: ReactNode }

/** Base map + zone layers, with overlays (legend, summary, and whatever `children` adds). */
export function MapView({ summary, children, ...layers }: Props) {
  return (
    <div className="map">
      {GOOGLE_MAPS_KEY && GOOGLE_MAPS_ID ? (
        <Suspense fallback={null}>
          <GoogleBaseMap apiKey={GOOGLE_MAPS_KEY} mapId={GOOGLE_MAPS_ID} {...layers} />
        </Suspense>
      ) : (
        <OpenBaseMap {...layers} />
      )}
      {summary && <MapSummary summary={summary} />}
      {children}
    </div>
  )
}
