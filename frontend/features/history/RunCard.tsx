import { useState } from 'react'

import type { JournalRunInfo } from '@/shared/api/history'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'
import { UndoDialog } from '@/shared/components/UndoDialog'
import { formatCount, formatDate, formatDateTime } from '@/shared/lib/format'

import { RunReportTable } from './RunReportTable'
import { RunStatusBadge } from './RunStatusBadge'

const KIND_TITLE: Record<JournalRunInfo['kind'], string> = {
  move_duplicates: 'Mover duplicatas',
  keep_duplicates: 'Manter as duas',
  cleanup: 'Limpeza',
  apply: 'Aplicar a revisão',
  undo: 'Desfazer',
  restore: 'Restaurar da lixeira',
  empty_trash: 'Esvaziar a lixeira',
}

type RunCardProps = {
  run: JournalRunInfo
}

// Uma execução do diário: quando foi, quantas operações deram certo e o relatório do resto.
export function RunCard({ run }: RunCardProps) {
  const [reportOpen, setReportOpen] = useState(false)
  const [undoOpen, setUndoOpen] = useState(false)

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          {KIND_TITLE[run.kind]}
          <RunStatusBadge status={run.status} />
          {run.undone && <Badge variant="outline">Desfeita</Badge>}
        </CardTitle>
        <CardDescription>
          {formatDateTime(run.started_at)}
          {run.undoes_run_id !== null && ` · desfaz a execução ${run.undoes_run_id}`}
        </CardDescription>
        {run.can_undo && (
          <CardAction>
            <Button variant="outline" onClick={() => setUndoOpen(true)}>
              Desfazer
            </Button>
          </CardAction>
        )}
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <p className="text-sm">
          {formatCount(run.done, 'feita', 'feitas')},{' '}
          {formatCount(run.skipped, 'pulada', 'puladas')},{' '}
          {formatCount(run.failed, 'falha', 'falhas')}
          {run.pending > 0 && `, ${formatCount(run.pending, 'pendente', 'pendentes')}`}.
        </p>
        {run.trash_emptied_at !== null && (
          <p className="text-sm text-muted-foreground">
            Sem desfazer: os arquivos foram apagados ao esvaziar a lixeira em{' '}
            {formatDate(run.trash_emptied_at)}.
          </p>
        )}
        <div>
          <Button variant="link" onClick={() => setReportOpen(!reportOpen)}>
            {reportOpen ? 'Esconder o relatório' : 'Ver o relatório'}
          </Button>
        </div>
        {reportOpen && <RunReportTable runId={run.id} />}
      </CardContent>
      <UndoDialog runId={run.id} open={undoOpen} onOpenChange={setUndoOpen} />
    </Card>
  )
}
