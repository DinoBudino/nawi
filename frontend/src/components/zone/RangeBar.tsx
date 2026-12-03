type Props = { p10: number; p50: number; p90: number }

/** p10–p90 interval with the p50 point, on a scale that leaves room on both sides. */
export function RangeBar({ p10, p50, p90 }: Props) {
  const min = p10 * 0.6
  const max = p90 * 1.25
  const at = (v: number) => `${((v - min) / (max - min)) * 100}%`
  return (
    <div className="range" aria-hidden>
      <div className="t" />
      <div className="r" style={{ left: at(p10), width: `calc(${at(p90)} - ${at(p10)})` }} />
      <div className="p" style={{ left: at(p50) }} />
    </div>
  )
}
