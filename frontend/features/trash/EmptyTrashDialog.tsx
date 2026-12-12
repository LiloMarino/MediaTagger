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

import { isPreviewChanged, useEmptyPreview, useEmptyTrash } from './api'

type EmptyTrashDialogProps = {
  open: boolean
  onOpenChange: (open: boolean) => void
}

// A confirmação de esvaziar: quantos arquivos e quanto espaço saem de vez do disco.
export function EmptyTrashDialog({ open, onOpenChange }: EmptyTrashDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Esvaziar a lixeira</DialogTitle>
          <DialogDescription>
            Os arquivos são apagados de vez do disco, sem volta. As execuções que mandaram arquivos
            para a lixeira deixam de ter o desfazer no Histórico.
          </DialogDescription>
        </DialogHeader>
        {open && <EmptyBody onDone={() => onOpenChange(false)} />}
      </DialogContent>
    </Dialog>
  )
}

function EmptyBody({ onDone }: { onDone: () => void }) {
  const { data: preview, error } = useEmptyPreview()
  const empty = useEmptyTrash()

  if (error) {
    return (
      <Alert variant="destructive">
        <AlertDescription>{error.message}</AlertDescription>
      </Alert>
    )
  }
  if (!preview) return <Skeleton className="h-16 w-full" />

  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm">
        Serão apagados {formatCount(preview.files, 'arquivo de mídia', 'arquivos de mídia')} e{' '}
        {formatCount(preview.sidecars, 'sidecar', 'sidecars')}, num total de{' '}
        {formatSize(preview.size_bytes)}.
      </p>
      {empty.error && (
        <Alert variant={isPreviewChanged(empty.error) ? 'default' : 'destructive'}>
          <AlertDescription>{empty.error.message}</AlertDescription>
        </Alert>
      )}
      <DialogFooter>
        <Button
          variant="destructive"
          disabled={empty.isPending || preview.files === 0}
          onClick={() => empty.mutate(preview.fingerprint, { onSuccess: onDone })}
        >
          {empty.isPending && <Spinner />}
          Apagar de vez
        </Button>
      </DialogFooter>
    </div>
  )
}
