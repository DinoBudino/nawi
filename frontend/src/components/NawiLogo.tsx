/** Ñawi mark: red open hexagon with a white location pin, plus the wordmark. */
export function NawiMark({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 100 100" aria-hidden focusable="false">
      <mask id="nawi-gap">
        <rect width="100" height="100" fill="#fff" />
        <rect x="44" y="70" width="12" height="30" fill="#000" />
      </mask>
      <path
        d="M50 8 L86.4 29 L86.4 71 L50 92 L13.6 71 L13.6 29 Z"
        fill="none"
        stroke="#f5161b"
        strokeWidth="12"
        strokeLinejoin="round"
        mask="url(#nawi-gap)"
      />
      <path
        fillRule="evenodd"
        fill="#fff"
        d="M50 80 C44 70 33 60 33 45 A17 17 0 0 1 67 45 C67 60 56 70 50 80 Z M50 38 A7 7 0 1 0 50 52 A7 7 0 1 0 50 38 Z"
      />
    </svg>
  )
}

export function NawiLogo() {
  return (
    <span className="logo" aria-label="Ñawi">
      <NawiMark />
      <span className="logo-word">ÑAWI</span>
    </span>
  )
}
