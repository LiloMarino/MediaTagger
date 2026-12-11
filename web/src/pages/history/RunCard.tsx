import { useState } from 'react'

import type { JournalRunInfo } from '@/api/history'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { formatCount, formatDateTime } from '@/pages/format'

import { RunReportTable } from './RunReportTable'
import { RunStatusBadge } from './RunStatusBadge'
import { UndoDialog } from './UndoDialog'

const KIND_TITLE: Record<JournalRunInfo['kind'], string> = {
  move_duplicates: 'Mover duplicatas',
  write_sidecars: 'Gravar sidecars',
  undo: 'Desfazer',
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
          {formatCount(run.done, 'feita', 'feitas')}, {formatCount(run.skipped, 'pulada', 'puladas')}
          , {formatCount(run.failed, 'falha', 'falhas')}
          {run.pending > 0 && `, ${formatCount(run.pending, 'pendente', 'pendentes')}`}.
        </p>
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
