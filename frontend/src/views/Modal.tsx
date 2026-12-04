import { useEffect, useId, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { InfoIcon } from '../components/icons'
import { useModalOpen } from './modalOpen'

/** Dialog over everything (rendered in <body>, above the drawer and the filter bar);
 *  closes on Escape or a click outside. */
export function Modal({
  title,
  kicker,
  helpText,
  onClose,
  children,
  wide,
}: {
  title: string
  kicker?: string
  helpText?: string
  onClose: () => void
  children: ReactNode
  wide?: boolean
}) {
  const open = useModalOpen()
  const helpId = useId()
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose, open])
  return createPortal(
    <div className={`backdrop modal-backdrop ${open ? 'modal-enter' : 'modal-exit'}`} aria-hidden={!open} onMouseDown={(e) => open && e.target === e.currentTarget && onClose()}>
      <div className={`modal card ${wide ? '' : 'narrow'}`} role="dialog" aria-modal="true" aria-label={title}>
        <header className="between">
          <div>
            {kicker && <span className="sec">{kicker}</span>}
            <h2 className={helpText ? 'modal-title-help' : undefined}>{title}
              {helpText && <span className="info-tip">
                <button type="button" className="info-tip-button" aria-label={`Información sobre ${title.toLowerCase()}`} aria-describedby={helpId}><InfoIcon size={17} /></button>
                <span className="info-tip-text" id={helpId} role="tooltip">{helpText}</span>
              </span>}
            </h2>
          </div>
          <button className="close" onClick={onClose} aria-label="Cerrar">
            ✕
          </button>
        </header>
        <div className="modal-body">{children}</div>
      </div>
    </div>,
    document.body,
  )
}
