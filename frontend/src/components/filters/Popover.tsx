import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { ChevronIcon } from '../icons'

type Props = {
  icon: ReactNode
  label: string
  title?: string
  /** Number shown on the button (e.g. active filters); hidden at 0. */
  badge?: number
  width?: number
  /** Extra class on the wrapper (e.g. to let it grow in the bar). */
  className?: string
  /** The content; as a function it receives `close`. */
  children: ReactNode | ((close: () => void) => ReactNode)
}

/** A toolbar button that opens a small panel under it; closes on outside click or Escape. */
export function Popover({ icon, label, title, badge = 0, width = 340, className = '', children }: Props) {
  const [open, setOpen] = useState(false)
  const [mounted, setMounted] = useState(false)
  const wrap = useRef<HTMLDivElement>(null)
  const panel = useRef<HTMLDivElement>(null)
  const [flip, setFlip] = useState(false) // open towards the left when it would leave the bar

  const show = () => {
    setMounted(true)
    setOpen(true)
  }
  const close = () => setOpen(false)

  useEffect(() => {
    if (open || !mounted) return
    const timeout = window.setTimeout(() => setMounted(false), 180)
    return () => window.clearTimeout(timeout)
  }, [open, mounted])

  useLayoutEffect(() => {
    if (!open || !panel.current || !wrap.current) return
    const bar = wrap.current.closest('.filterbar')?.getBoundingClientRect()
    const left = wrap.current.getBoundingClientRect().left
    setFlip(Boolean(bar) && left + width > bar!.right - 8)
  }, [open, mounted, width])

  useEffect(() => {
    if (!open) return
    const outside = (e: MouseEvent) => {
      if (!wrap.current?.contains(e.target as Node)) close()
    }
    document.addEventListener('mousedown', outside)
    return () => document.removeEventListener('mousedown', outside)
  }, [open])

  return (
    <div
      className={`popover-wrap ${className}`}
      ref={wrap}
      onKeyDown={(e) => {
        if (e.key !== 'Escape' || !open) return
        e.stopPropagation() // closes only this panel, not the zone card behind it
        close()
      }}
    >
      <button
        className={`btn ghost tool ${open ? 'open' : ''}`}
        aria-expanded={open}
        aria-haspopup="dialog"
        title={title}
        onClick={() => (open ? close() : show())}
      >
        {icon} <span className="pop-label">{label}</span>
        {badge > 0 && <span className="count-badge">{badge}</span>}
        <ChevronIcon size={14} />
      </button>
      {mounted && (
        <div
          ref={panel}
          className={`card popover ${flip ? 'flip' : ''} ${open ? 'popover-open' : 'popover-closing'}`}
          role="dialog"
          aria-label={label}
          aria-hidden={!open}
          style={{ width }}
        >
          {typeof children === 'function' ? children(close) : children}
        </div>
      )}
    </div>
  )
}
