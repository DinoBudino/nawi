/** Short, interruptible camera movement for zone and search selection. */
export const CAMERA_MOVE_MS = 560
export const ZONE_CARD_OFFSET_PX = 120

export const easeOutCubic = (t: number) => 1 - (1 - t) ** 3

/** Leave room for the ranking and the selected zone card. */
export const zoneInComfortableView = (x: number, y: number, width: number, height: number) => {
  const sideMargin = Math.min(376, width * 0.32)
  const topMargin = Math.min(80, height * 0.15)
  const bottomMargin = Math.min(60, height * 0.15)
  return x >= sideMargin && x <= width - sideMargin && y >= topMargin && y <= height - bottomMargin
}

/** Screen position at Google's default north-up, flat camera. */
export const projectGooglePoint = (
  lat: number,
  lng: number,
  center: { lat: number; lng: number },
  zoom: number,
  width: number,
  height: number,
) => {
  const scale = (256 * 2 ** zoom) / (2 * Math.PI)
  const mercatorY = (latitude: number) => Math.log(Math.tan(Math.PI / 4 + (latitude * Math.PI) / 360))
  const longitudeDelta = ((lng - center.lng + 540) % 360) - 180
  return {
    x: width / 2 + (longitudeDelta * Math.PI / 180) * scale,
    y: height / 2 - (mercatorY(lat) - mercatorY(center.lat)) * scale,
  }
}

/** Google Maps has no animated offset option, so shift its final center east. */
export const longitudeWithCardOffset = (lng: number, zoom: number) =>
  lng + (ZONE_CARD_OFFSET_PX * 360) / (256 * 2 ** zoom)
