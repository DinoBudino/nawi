export function LoadingState({ label = 'Cargando información…', compact = false }: { label?: string; compact?: boolean }) {
  return (
    <div className={`loading-state ${compact ? 'compact' : ''}`} role="status" aria-live="polite">
      <span className="loading-spinner" aria-hidden="true" />
      <span>{label}</span>
    </div>
  )
}
