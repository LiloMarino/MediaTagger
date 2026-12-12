import { Alert, AlertDescription } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/shared/components/ui/dialog'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Spinner } from '@/shared/components/ui/spinner'
import { formatCount, formatSize } from '@/shared/lib/format'

import { isPreviewChanged, useDiscardMarked, useDiscardPreview } from './api'

type DiscardDialogProps = {
  open: boolean
  onOpenChange: (open: boolean) => void
  onDone: () => void
}

// A prévia do descarte: quantas fotos e quanto espaço saem da entrada, antes de ir para a Lixeira.
export function DiscardDialog({ open, onOpenChange, onDone }: DiscardDialogProps) {
  const { data: preview, error } = useDiscardPreview(open)
  const discard = useDiscardMarked()

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Descartar as fotos marcadas</DialogTitle>
          <DialogDescription>
            Nada é apagado: cada foto vai para a Lixeira do app, com o sidecar, e o Histórico
            desfaz. Quem volta da Lixeira ou do Histórico chega à entrada sem decisão.
          </DialogDescription>
        </DialogHeader>
        {error && (
          <Alert variant="destructive">
            <AlertDescription>{error.message}</AlertDescription>
          </Alert>
        )}
        {!preview && !error && <Skeleton className="h-10 w-full" />}
        {preview && (
          <p className="text-sm tabular-nums">
            {formatCount(preview.items.length, 'foto vai', 'fotos vão')} para a Lixeira,{' '}
            {formatSize(preview.size_bytes)} saem da entrada.
          </p>
        )}
        {discard.error && (
          <Alert variant={isPreviewChanged(discard.error) ? 'default' : 'destructive'}>
            <AlertDescription>{discard.error.message}</AlertDescription>
          </Alert>
        )}
        <DialogFooter>
          <Button
            disabled={!preview || preview.items.length === 0 || discard.isPending}
            onClick={() =>
              preview && discard.mutate({ fingerprint: preview.fingerprint }, { onSuccess: onDone })
            }
          >
            {discard.isPending && <Spinner />}
            Descartar
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
