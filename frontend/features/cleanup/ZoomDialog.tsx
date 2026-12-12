import type { KeyboardEvent } from 'react'

import { Button } from '@/shared/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/shared/components/ui/dialog'
import { Kbd } from '@/shared/components/ui/kbd'
import { formatDateTimeShort } from '@/shared/lib/format'

import type { CleanupPhoto } from './api'
import { PhotoBadges } from './PhotoBadges'

type Decision = CleanupPhoto['decision']

type ZoomDialogProps = {
  // A foto aberta; a janela fecha quando ela some da lista.
  photo: CleanupPhoto | null
  blurLimit: number
  onStep: (step: number) => void
  onDecide: (decision: Decision) => void
  onClose: () => void
}

const DECISION_KEYS: Record<string, Decision> = { x: 'discard', p: 'keep', u: null }

// A foto maior, de uma rota que serve uma prévia de até 1600 px (o original não é carregado), com
// o que o app sabe dela. As setas e as teclas X, P e U valem aqui como na grade.
export function ZoomDialog({ photo, blurLimit, onStep, onDecide, onClose }: ZoomDialogProps) {
  const handleKeyDown = (event: KeyboardEvent) => {
    if (event.ctrlKey || event.metaKey || event.altKey) return
    if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
      event.preventDefault()
      onStep(event.key === 'ArrowLeft' ? -1 : 1)
      return
    }
    if (event.key === ' ') {
      event.preventDefault()
      onClose()
      return
    }
    const decision = DECISION_KEYS[event.key.toLowerCase()]
    if (decision !== undefined) {
      event.preventDefault()
      onDecide(decision)
    }
  }

  return (
    <Dialog open={photo !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent size="lg" className="sm:max-w-4xl" onKeyDown={handleKeyDown}>
        {photo && (
          <>
            <DialogHeader>
              <DialogTitle className="pr-8 break-all">{photo.relative_path}</DialogTitle>
              <DialogDescription>
                {formatDateTimeShort(photo.taken_at)}
                {photo.width !== null &&
                  photo.height !== null &&
                  ` · ${photo.width} × ${photo.height}`}
              </DialogDescription>
            </DialogHeader>
            {/* Foto */}
            <div className="flex max-h-[65vh] items-center justify-center overflow-hidden rounded-lg bg-border">
              <img
                key={photo.item_id}
                src={`/api/cleanup/items/${photo.item_id}/zoom`}
                alt={photo.relative_path}
                className="max-h-[65vh] object-contain"
              />
            </div>
            {/* Sinais */}
            <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
              <PhotoBadges photo={photo} />
              <p className="text-muted-foreground tabular-nums">
                {photo.sharpness === null
                  ? 'Nitidez ainda não calculada.'
                  : `Nitidez ${photo.sharpness.toFixed(0)} (limite ${blurLimit}): ${
                      photo.sharpness < blurLimit
                        ? 'abaixo, parece tremida'
                        : 'acima, parece nítida'
                    }.`}
              </p>
            </div>
            {/* Decisão */}
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="outline" onClick={() => onDecide('discard')}>
                Descartar <Kbd>X</Kbd>
              </Button>
              <Button variant="outline" onClick={() => onDecide('keep')}>
                Manter <Kbd>P</Kbd>
              </Button>
              <Button variant="outline" onClick={() => onDecide(null)}>
                Sem decisão <Kbd>U</Kbd>
              </Button>
              <span className="ml-auto flex items-center gap-1.5 text-xs text-muted-foreground">
                <Kbd>←</Kbd>
                <Kbd>→</Kbd>
                outras fotos
                <Kbd>Espaço</Kbd>
                fechar
              </span>
            </div>
          </>
        )}
      </DialogContent>
    </Dialog>
  )
}
