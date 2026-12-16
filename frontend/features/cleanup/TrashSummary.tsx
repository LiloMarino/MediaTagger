import { TrashIcon } from 'lucide-react'

import { InfoHint } from '@/shared/components/InfoHint'
import { Button } from '@/shared/components/ui/button'
import { Card, CardContent } from '@/shared/components/ui/card'
import { Kbd } from '@/shared/components/ui/kbd'
import { formatCount, formatNumber } from '@/shared/lib/format'

import type { CleanupSummary } from './api'
import { REASON_COUNTS } from './labels'

type TrashSummaryProps = {
  summary: CleanupSummary
  // Outra tarefa em curso: o envio espera ela terminar.
  disabled: boolean
  onSend: () => void
}

// O que vai para a Lixeira ao enviar: as descartadas por você e as automáticas, de todas as abas.
export function TrashSummary({ summary, disabled, onSend }: TrashSummaryProps) {
  const total = summary.marked
  const reasons = summary.auto_by_reason
    .map(({ reason, count }) => formatCount(count, ...REASON_COUNTS[reason]))
    .join(', ')

  return (
    <Card size="sm">
      <CardContent className="flex h-full flex-wrap items-center gap-x-5 gap-y-3">
        {/* Total a enviar */}
        <div className="flex flex-col gap-0.5">
          <span className="text-xs text-muted-foreground">
            {total > 0 ? 'Para a Lixeira, de todas as abas' : 'Para a Lixeira'}
          </span>
          <span className="font-heading text-xl leading-tight font-semibold tabular-nums">
            {total > 0 ? formatCount(total, 'descartada', 'descartadas') : 'Nenhuma descartada'}
          </span>
          <span className="flex items-center gap-1 text-xs text-muted-foreground">
            {total > 0 ? (
              `${formatNumber(summary.discarded)} por você + ${formatCount(summary.auto, 'automática', 'automáticas')}`
            ) : (
              <>
                Descarte com <Kbd>X</Kbd> ou deixe as automáticas
              </>
            )}
            {summary.auto > 0 && (
              <InfoHint>
                <p>As automáticas vêm de {reasons}.</p>
              </InfoHint>
            )}
          </span>
        </div>

        {/* Envio */}
        <Button className="ml-auto" disabled={total === 0 || disabled} onClick={onSend}>
          <TrashIcon aria-hidden />
          Mandar {formatNumber(total)} para a Lixeira
        </Button>
      </CardContent>
    </Card>
  )
}
