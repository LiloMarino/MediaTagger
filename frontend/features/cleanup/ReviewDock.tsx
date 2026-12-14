import { CheckIcon, TrashIcon } from 'lucide-react'

import { Button } from '@/shared/components/ui/button'
import { Kbd } from '@/shared/components/ui/kbd'

type ReviewDockProps = {
  // A decisão está a caminho do servidor.
  disabled: boolean
  onDiscard: () => void
  onSkip: () => void
  onKeep: () => void
}

// A barra das três ações da foto da vez: descartar, pular e manter, cada uma com a tecla.
export function ReviewDock({ disabled, onDiscard, onSkip, onKeep }: ReviewDockProps) {
  return (
    <div className="surface-bar grid w-full max-w-xl grid-cols-3 gap-2.5 rounded-2xl p-2.5 shadow-bar">
      <Button variant="outline-destructive" size="xl" disabled={disabled} onClick={onDiscard}>
        <Kbd>←</Kbd>
        <TrashIcon aria-hidden />
        Descartar
      </Button>
      <Button variant="outline" size="xl" disabled={disabled} onClick={onSkip}>
        <Kbd>Espaço</Kbd>
        Pular
      </Button>
      <Button variant="outline-success" size="xl" disabled={disabled} onClick={onKeep}>
        Manter
        <CheckIcon aria-hidden />
        <Kbd>→</Kbd>
      </Button>
    </div>
  )
}
