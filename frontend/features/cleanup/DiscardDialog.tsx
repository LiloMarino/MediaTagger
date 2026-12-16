import type { JobInfo } from '@/shared/api/jobs'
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
import { formatCount, formatNumber, formatSize } from '@/shared/lib/format'

import { type CleanupPreview, isPreviewChanged, useDiscardMarked, useDiscardPreview } from './api'
import { REASON_COUNTS } from './labels'

// Quem decidiu o descarte de cada foto da prévia: quantas por você, quantas automáticas e, destas,
// o detalhe por motivo ("4 prints, 2 tremidas").
function countOrigins(items: CleanupPreview['items']) {
  const byYou = items.filter((item) => item.decision === 'discard').length
  const reasons = new Map<string, number>()
  for (const item of items) {
    if (item.decision === null && item.reason) {
      reasons.set(item.reason, (reasons.get(item.reason) ?? 0) + 1)
    }
  }
  const automatic = [...reasons.values()].reduce((sum, count) => sum + count, 0)
  const details = (Object.keys(REASON_COUNTS) as (keyof typeof REASON_COUNTS)[])
    .filter((reason) => reasons.has(reason))
    .map((reason) => formatCount(reasons.get(reason) ?? 0, ...REASON_COUNTS[reason]))
  return { byYou, automatic, details }
}

type DiscardDialogProps = {
  open: boolean
  onOpenChange: (open: boolean) => void
  // Recebe a tarefa de envio que o servidor aceitou: é por ela que a tela acha a execução do diário.
  onDone: (queueId: JobInfo['queue_id']) => void
  // Fecha o diálogo e leva à aba das automáticas, para conferir antes de mandar.
  onSeeAuto: () => void
}

// A prévia do envio: quantas fotos descartadas e quanto espaço saem da entrada para a Lixeira.
export function DiscardDialog({ open, onOpenChange, onDone, onSeeAuto }: DiscardDialogProps) {
  const { data: preview, error } = useDiscardPreview(open)
  const discard = useDiscardMarked()
  const origins = preview && countOrigins(preview.items)
  const sendLabel = preview
    ? `Mandar ${formatNumber(preview.items.length)} para a Lixeira`
    : 'Mandar para a Lixeira'

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{sendLabel}</DialogTitle>
          <DialogDescription>
            Nada é apagado: cada foto descartada vai para a Lixeira do app, com o sidecar, e o
            Histórico desfaz. Quem volta da Lixeira ou do Histórico chega à entrada sem decisão.
          </DialogDescription>
        </DialogHeader>
        {error && (
          <Alert variant="destructive">
            <AlertDescription>{error.message}</AlertDescription>
          </Alert>
        )}
        {!preview && !error && <Skeleton className="h-10 w-full" />}
        {preview && (
          <div className="flex flex-col gap-1 text-sm tabular-nums">
            <p>
              {formatCount(preview.items.length, 'foto vai', 'fotos vão')} para a Lixeira,{' '}
              {formatSize(preview.size_bytes)} saem da entrada.
            </p>
            {origins && (
              <p className="text-muted-foreground">
                {formatNumber(origins.byYou)} por você,{' '}
                {formatCount(origins.automatic, 'automática', 'automáticas')}
                {origins.details.length > 0 && ` (${origins.details.join(', ')})`}.
              </p>
            )}
            {origins && origins.automatic > 0 && (
              <div>
                <Button variant="link" onClick={onSeeAuto}>
                  {origins.automatic === 1
                    ? 'Ver a 1 automática'
                    : `Ver as ${formatNumber(origins.automatic)} automáticas`}
                </Button>
              </div>
            )}
          </div>
        )}
        {discard.error && (
          <Alert variant={isPreviewChanged(discard.error) ? 'default' : 'destructive'}>
            <AlertDescription>{discard.error.message}</AlertDescription>
          </Alert>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Cancelar
          </Button>
          <Button
            disabled={!preview || preview.items.length === 0 || discard.isPending}
            onClick={() =>
              preview &&
              discard.mutate(
                { fingerprint: preview.fingerprint },
                { onSuccess: (job) => onDone(job.queue_id) },
              )
            }
          >
            {discard.isPending && <Spinner />}
            {sendLabel}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
