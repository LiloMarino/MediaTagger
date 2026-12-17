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
import { formatCount } from '@/shared/lib/format'
import { ROLE_SUFFIX } from '@/shared/lib/operationRole'

import { isPreviewChanged, useRestore, useRestorePreview } from './api'
import type { RestorePreview, TrashItem } from './api'

// As ações da restauração que movem algo no disco; as outras só registram por que nada foi tocado.
const RESTORING_ACTIONS = new Set<RestorePreview['steps'][number]['action']>([
  'restore',
  'restore_sidecar',
])

type RestoreDialogProps = {
  // As mídias a restaurar; vazio com o diálogo fechado.
  operationIds: TrashItem['operation_id'][]
  onClose: () => void
  // Chamado quando a restauração é confirmada, antes de o diálogo fechar.
  onRestored?: () => void
}

// A prévia da restauração: cada arquivo, para onde volta e o que o disco de agora pede.
export function RestoreDialog({ operationIds, onClose, onRestored }: RestoreDialogProps) {
  const open = operationIds.length > 0

  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent size="lg">
        <DialogHeader>
          <DialogTitle>Restaurar da lixeira</DialogTitle>
          <DialogDescription>
            Cada arquivo volta ao caminho de onde saiu, com o sidecar. Onde o caminho já tem outro
            arquivo nada é tocado: a prévia mostra o conflito.
          </DialogDescription>
        </DialogHeader>
        {open && (
          <RestoreBody operationIds={operationIds} onDone={onClose} onRestored={onRestored} />
        )}
      </DialogContent>
    </Dialog>
  )
}

type RestoreBodyProps = {
  operationIds: TrashItem['operation_id'][]
  onDone: () => void
  onRestored?: () => void
}

function RestoreBody({ operationIds, onDone, onRestored }: RestoreBodyProps) {
  const { data: preview, error } = useRestorePreview(operationIds)
  const restore = useRestore(operationIds)

  if (error) {
    return (
      <Alert variant="destructive">
        <AlertDescription>{error.message}</AlertDescription>
      </Alert>
    )
  }
  if (!preview) return <Skeleton className="h-24 w-full" />

  const restorable = preview.steps.filter((step) => RESTORING_ACTIONS.has(step.action)).length

  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm">
        {formatCount(restorable, 'arquivo volta', 'arquivos voltam')} de{' '}
        {formatCount(preview.steps.length, 'operação', 'operações')}.
      </p>
      {/* Arquivos */}
      <ul className="flex max-h-72 flex-col gap-2 overflow-y-auto rounded-lg border p-2">
        {preview.steps.map((step) => (
          <li key={step.operation_id} className="text-xs">
            <p className="break-all">
              {step.source}
              {ROLE_SUFFIX[step.role]}
            </p>
            <p className="text-muted-foreground">{step.message}</p>
          </li>
        ))}
      </ul>
      {restore.error && (
        <Alert variant={isPreviewChanged(restore.error) ? 'default' : 'destructive'}>
          <AlertDescription>{restore.error.message}</AlertDescription>
        </Alert>
      )}
      <DialogFooter>
        <Button
          disabled={restore.isPending || restorable === 0}
          onClick={() =>
            restore.mutate(preview.fingerprint, {
              onSuccess: () => {
                onRestored?.()
                onDone()
              },
            })
          }
        >
          {restore.isPending && <Spinner />}
          Restaurar
        </Button>
      </DialogFooter>
    </div>
  )
}
