import { isUndoPreviewChanged, useUndoPreview, useUndoRun } from '@/shared/api/history'
import type { JournalRunInfo, UndoPreview } from '@/shared/api/history'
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

// As ações do desfazer que mudam algo no disco; as outras só registram por que nada foi tocado.
const RESTORING_ACTIONS = new Set<UndoPreview['steps'][number]['action']>([
  'restore',
  'remove_copy',
  'restore_sidecar',
  'remove_sidecar',
  'unkeep',
])

type UndoDialogProps = {
  runId: JournalRunInfo['id']
  open: boolean
  onOpenChange: (open: boolean) => void
}

// A prévia do desfazer: cada arquivo, para onde volta e o que o disco de agora pede.
export function UndoDialog({ runId, open, onOpenChange }: UndoDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent size="lg">
        <DialogHeader>
          <DialogTitle>Desfazer a execução</DialogTitle>
          <DialogDescription>
            Cada arquivo volta ao que era antes da execução: o movido volta para a origem, e o
            sidecar que recebeu tags volta ao conteúdo de antes. Só saem do disco a cópia que já tem
            o mesmo conteúdo na origem e o sidecar que a própria gravação criou.
          </DialogDescription>
        </DialogHeader>
        {open && <UndoBody runId={runId} onDone={() => onOpenChange(false)} />}
      </DialogContent>
    </Dialog>
  )
}

type UndoBodyProps = {
  runId: JournalRunInfo['id']
  onDone: () => void
}

function UndoBody({ runId, onDone }: UndoBodyProps) {
  const { data: preview, error } = useUndoPreview(runId)
  const undo = useUndoRun(runId)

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
      {undo.error && (
        <Alert variant={isUndoPreviewChanged(undo.error) ? 'default' : 'destructive'}>
          <AlertDescription>{undo.error.message}</AlertDescription>
        </Alert>
      )}
      <DialogFooter>
        <Button
          disabled={undo.isPending}
          onClick={() => undo.mutate(preview.fingerprint, { onSuccess: onDone })}
        >
          {undo.isPending && <Spinner />}
          Desfazer a execução
        </Button>
      </DialogFooter>
    </div>
  )
}
