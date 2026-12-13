import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'
import { formatNumber } from '@/shared/lib/format'

import type { RunInfo } from './api'
import { formatDate } from './format'
import { RunStatusBadge } from './RunStatusBadge'

// O que explica a rodada: o modelo, o mosaico, o calendário e o sorteio que ela guardou.
export function RunSummaryCard({ run }: { run: RunInfo }) {
  return (
    <Card size="sm">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          Rodada {run.id} · {run.model}
          <RunStatusBadge status={run.status} />
        </CardTitle>
        <CardDescription>
          {formatDate(run.created_at)} · {formatNumber(run.processed)} de {formatNumber(run.total)}{' '}
          grupos processados
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-1 text-sm">
        <p className="text-muted-foreground">
          Mosaico de {run.mosaic_size} mídias ·{' '}
          {run.use_calendar && run.events_branch
            ? `calendário de eventos do ramo ${run.events_branch}`
            : 'sem o calendário de eventos'}{' '}
          · {run.similar_photos ? 'com fotos parecidas' : 'sem fotos parecidas'}
          {run.simulate_approvals && ' · com aprovações simuladas'}
        </p>
        <p className="text-muted-foreground">
          Servidor {run.base_url} · lado maior {formatNumber(run.max_side)} px · amostra pedida de{' '}
          {formatNumber(run.requested_size)} grupos · semente {run.seed}
        </p>
      </CardContent>
    </Card>
  )
}
