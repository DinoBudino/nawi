import { useEffect, useState, type ReactNode } from 'react'
import { ModalOpenContext } from './modalOpen'

const EXIT_MS = 180

/** Keep a closing dialog mounted until its exit animation finishes. */
export function ModalPresence({ open, children }: { open: boolean; children: ReactNode }) {
  const [presence, setPresence] = useState({ open, mounted: open, content: children })

  if (presence.open !== open || (open && presence.content !== children)) {
    setPresence({ open, mounted: open || presence.mounted, content: open ? children : presence.content })
  }

  useEffect(() => {
    if (open || !presence.mounted) return
    const timer = window.setTimeout(() => setPresence((current) => ({ ...current, mounted: false })), EXIT_MS)
    return () => window.clearTimeout(timer)
  }, [open, presence.mounted])

  if (!open && !presence.mounted) return null

  return (
    <ModalOpenContext.Provider value={open}>
      {open ? children : presence.content}
    </ModalOpenContext.Provider>
  )
}
