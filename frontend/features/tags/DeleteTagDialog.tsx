import type { AppTag } from '@/shared/api/tags'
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
import { Spinner } from '@/shared/components/ui/spinner'
import { formatCount } from '@/shared/lib/format'

type DeleteTagDialogProps = {
  tag: AppTag
  // Quantas tags estão abaixo dela e saem junto.
  below: number
  pending: boolean
  error: string | null
  onConfirm: () => void
  onClose: () => void
}

export function DeleteTagDialog({
  tag,
  below,
  pending,
  error,
  onConfirm,
  onClose,
}: DeleteTagDialogProps) {
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Apagar {tag.path}</DialogTitle>
          <DialogDescription>
            A tag sai da lista e o modelo deixa de sugeri-la.
            {below > 0 && ` As ${formatCount(below, 'tag', 'tags')} abaixo dela saem junto.`} As
            fotos que já estão na Biblioteca continuam com a tag no sidecar.
          </DialogDescription>
        </DialogHeader>
        {error && (
          <Alert variant="destructive">
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Cancelar
          </Button>
          <Button variant="destructive" disabled={pending} onClick={onConfirm}>
            {pending && <Spinner />}
            Apagar
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
