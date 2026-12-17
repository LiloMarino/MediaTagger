import type { KeyboardEvent } from 'react'

import { PreviewImage } from '@/shared/components/PreviewImage'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/shared/components/ui/dialog'
import { Kbd } from '@/shared/components/ui/kbd'
import { formatSize } from '@/shared/lib/format'

import { type TrashItem, videoSrc, zoomSrc } from './api'

type TrashZoomDialogProps = {
  // A mídia aberta; a janela fecha quando ela some da lista.
  item: TrashItem | null
  onStep: (step: number) => void
  onRestore: (operationId: TrashItem['operation_id']) => void
  onClose: () => void
}

// A foto maior, na prévia de até 1600 px, ou o vídeo no player, com o caminho de onde saiu. As
// setas andam entre as mídias e o Espaço fecha, como na grade.
export function TrashZoomDialog({ item, onStep, onRestore, onClose }: TrashZoomDialogProps) {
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
    }
  }

  return (
    <Dialog open={item !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent size="xl" onKeyDown={handleKeyDown}>
        {item && (
          <>
            <DialogHeader>
              <DialogTitle className="pr-8 break-all">{item.origin_path}</DialogTitle>
              <DialogDescription className="flex flex-wrap items-center gap-2">
                {formatSize(item.size_bytes)}
                {item.has_sidecar && <Badge variant="outline">Com sidecar</Badge>}
              </DialogDescription>
            </DialogHeader>
            {/* Mídia */}
            <PreviewImage
              key={item.operation_id}
              src={zoomSrc(item)}
              videoSrc={videoSrc(item)}
              alt={item.origin_path}
            />
            {/* Ações */}
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="outline" onClick={() => onRestore(item.operation_id)}>
                Restaurar
              </Button>
              <span className="ml-auto flex items-center gap-1.5 text-xs text-muted-foreground">
                <Kbd>←</Kbd>
                <Kbd>→</Kbd>
                outras mídias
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
