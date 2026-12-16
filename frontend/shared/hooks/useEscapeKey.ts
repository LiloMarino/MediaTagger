import { useEffect, useEffectEvent } from 'react'

// Chama `onEscape` quando o Esc é apertado em qualquer lugar da página. Dentro de um diálogo o Esc
// é do diálogo, que fecha.
export function useEscapeKey(onEscape: () => void) {
  const handleEscape = useEffectEvent(onEscape)

  useEffect(() => {
    const listener = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      const target = event.target
      if (target instanceof Element && target.closest('[role="dialog"]')) return
      handleEscape()
    }
    window.addEventListener('keydown', listener)
    return () => window.removeEventListener('keydown', listener)
  }, [])
}
