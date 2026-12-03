export const CENTER = { lat: -8.07, lng: -79.035 }
export const ZOOM = 12
export const FOCUS_ZOOM = 15 // a selected zone fills a good part of the map

// Free vector base map (OpenStreetMap data), no key or account needed.
export const OPEN_MAP_STYLE = 'https://tiles.openfreemap.org/styles/positron'
export const OPEN_MAP_STYLE_DARK = 'https://tiles.openfreemap.org/styles/dark'

// Optional: Google Maps is used instead when both values are set in frontend/.env
export const GOOGLE_MAPS_KEY = import.meta.env.VITE_GOOGLE_MAPS_API_KEY as string | undefined
export const GOOGLE_MAPS_ID = import.meta.env.VITE_GOOGLE_MAPS_MAP_ID as string | undefined
