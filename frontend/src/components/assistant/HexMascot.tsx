/** Ñawi's assistant mascot: a hexagon with an orange outline and two little eyes that blink. */
export function HexMascot() {
  return (
    <svg className="hex-mascot" viewBox="0 0 32 32" width="32" height="32" aria-hidden="true" focusable="false">
      <polygon
        className="hex-mascot-body"
        points="16,2.5 27.7,9.25 27.7,22.75 16,29.5 4.3,22.75 4.3,9.25"
        strokeLinejoin="round"
      />
      <ellipse className="hex-mascot-eye" cx="11.5" cy="16" rx="2" ry="3" />
      <ellipse className="hex-mascot-eye" cx="20.5" cy="16" rx="2" ry="3" />
    </svg>
  )
}
