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

// "2 por você, 7 automáticas (4 prints, 2 tremidas, 1 resolução baixa)": quem decidiu o descarte
// de cada foto da prévia.
function describeOrigins(items: CleanupPreview['items']) {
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
  return `${formatNumber(byYou)} por você, ${formatCount(automatic, 'automática', 'automáticas')}${
    details.length > 0 ? ` (${details.join(', ')})` : ''
  }`
}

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
          <div className="flex flex-col gap-1 text-sm tabular-nums">
            <p>
              {formatCount(preview.items.length, 'foto vai', 'fotos vão')} para a Lixeira,{' '}
              {formatSize(preview.size_bytes)} saem da entrada.
            </p>
            <p className="text-muted-foreground">{describeOrigins(preview.items)}.</p>
          </div>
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
