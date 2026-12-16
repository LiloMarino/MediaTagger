import type { KeyboardEvent } from 'react'

import { PreviewImage } from '@/shared/components/PreviewImage'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/shared/components/ui/dialog'
import { Kbd } from '@/shared/components/ui/kbd'
import { formatDateTimeShort } from '@/shared/lib/format'

import { type CleanupPhoto, videoSrc, zoomSrc } from './api'

type PhotoViewerDialogProps = {
  // A foto aberta; vazia, a janela fica fechada.
  photo: CleanupPhoto | null
  onClose: () => void
}

// A prévia de até 1600 px de uma foto, ou o vídeo no player, ampliados. Z e Esc fecham.
export function PhotoViewerDialog({ photo, onClose }: PhotoViewerDialogProps) {
  const handleKeyDown = (event: KeyboardEvent) => {
    if (event.key.toLowerCase() === 'z' && !event.ctrlKey && !event.metaKey && !event.altKey) {
      event.preventDefault()
      onClose()
    }
  }

  return (
    <Dialog open={photo !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent size="wide" onKeyDown={handleKeyDown}>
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
            {/* Mídia */}
            <PreviewImage
              size="large"
              src={zoomSrc(photo)}
              videoSrc={videoSrc(photo)}
              alt={photo.relative_path}
            />
            <p className="flex items-center justify-end gap-1.5 text-xs text-muted-foreground">
              <Kbd>Z</Kbd>
              ou
              <Kbd>Esc</Kbd>
              fecham
            </p>
          </>
        )}
      </DialogContent>
    </Dialog>
  )
}
