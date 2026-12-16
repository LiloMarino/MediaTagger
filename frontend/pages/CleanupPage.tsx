import { useEffect, useState } from 'react'
import { useLocation, useSearchParams } from 'react-router'

import { useCalculateSignals, useCleanupSummary, useRemark } from '@/features/cleanup/api'
import { CleanupGrid } from '@/features/cleanup/CleanupGrid'
import { CleanupLimitsCard } from '@/features/cleanup/CleanupLimitsCard'
import { CleanupTabs } from '@/features/cleanup/CleanupTabs'
import { DiscardDialog } from '@/features/cleanup/DiscardDialog'
import { DiscardNotice } from '@/features/cleanup/DiscardNotice'
import { parseTab } from '@/features/cleanup/labels'
import { TrashSummary } from '@/features/cleanup/TrashSummary'
import { useConfig } from '@/shared/api/config'
import { useFlow } from '@/shared/api/flow'
import { useCurrentJob } from '@/shared/api/jobs'
import { StageJobCard } from '@/shared/components/JobProgressCard'
import { NextStepCard } from '@/shared/components/NextStepCard'
import { PageHeader } from '@/shared/components/PageHeader'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { formatCount, formatProportion } from '@/shared/lib/format'

export function CleanupPage() {
  const { data: job } = useCurrentJob()
  const { data: config } = useConfig()
  const { data: flow } = useFlow()
  const { data: summary } = useCleanupSummary()
  const remark = useRemark()
  const signals = useCalculateSignals()
  const [discarding, setDiscarding] = useState(false)
  // A tarefa do último envio para a Lixeira; a revisão uma a uma volta para cá com a dela.
  const location = useLocation()
  const [sentQueueId, setSentQueueId] = useState<number | null>(location.state?.sentQueueId ?? null)
  const [params, setParams] = useSearchParams()
  const tab = parseTab(params.get('state'))

  // As fotos inventariadas antes da Limpeza ganham os sinais na primeira abertura: um pedido só
  // por visita, e a tarefa entra na fila como qualquer outra.
  const missingSignals = summary?.missing_signals ?? 0
  const { mutate: startSignals, isIdle: signalsNotRequested } = signals
  const canStartSignals = signalsNotRequested && !job
  useEffect(() => {
    if (missingSignals > 0 && canStartSignals) startSignals()
  }, [missingSignals, canStartSignals, startSignals])

  return (
    <div className="flex flex-col gap-4">
      {/* Cabeçalho */}
      <PageHeader
        title="Limpeza"
        description="Etapa opcional: prints, fotos tremidas e de resolução baixa chegam sugeridos para descarte."
        back={{ to: '/duplicates', label: 'Duplicatas' }}
      />

      {/* Limites da sugestão e o que vai para a Lixeira */}
      <div className="flex flex-wrap items-stretch gap-4">
        {config && (
          <div className="flex min-w-0 flex-1 *:flex-1">
            <CleanupLimitsCard
              blurLimit={config.config.cleanup.blur_limit}
              minSide={config.config.cleanup.min_side}
              lastMarking={summary}
              onRemark={() => remark.mutate()}
              remarkDisabled={remark.isPending || !!job}
              remarking={remark.isPending}
            />
          </div>
        )}
        {summary && (
          <TrashSummary summary={summary} disabled={!!job} onSend={() => setDiscarding(true)} />
        )}
      </div>

      {/* Progresso do trabalho em curso */}
      <StageJobCard kinds={['cleanup_signals', 'cleanup']} />

      {/* Erros e avisos */}
      {remark.error && (
        <Alert variant="destructive">
          <AlertTitle>Não foi possível marcar de novo</AlertTitle>
          <AlertDescription>{remark.error.message}</AlertDescription>
        </Alert>
      )}
      {signals.error && (
        <Alert variant="destructive">
          <AlertTitle>Não foi possível calcular os sinais</AlertTitle>
          <AlertDescription>{signals.error.message}</AlertDescription>
        </Alert>
      )}
      {missingSignals > 0 && (
        <p className="text-sm text-muted-foreground">
          {formatCount(missingSignals, 'foto ainda sem os sinais', 'fotos ainda sem os sinais')} da
          nitidez e do EXIF: a sugestão dela aparece quando o cálculo termina.
        </p>
      )}
      {sentQueueId !== null && (
        <DiscardNotice queueId={sentQueueId} onClose={() => setSentQueueId(null)} />
      )}

      {/* Abas por decisão */}
      {summary && (
        <CleanupTabs
          value={tab}
          summary={summary}
          onChange={(next) => setParams(next === 'all' ? {} : { state: next }, { replace: true })}
        />
      )}

      {/* Grade por dia */}
      {!summary && <Skeleton className="h-40 w-full" />}
      {summary && config && (
        <CleanupGrid
          key={tab}
          state={tab}
          summary={summary}
          blurLimit={config.config.cleanup.blur_limit}
          minSide={config.config.cleanup.min_side}
        />
      )}

      {/* Próxima etapa */}
      <NextStepCard
        to="/classification"
        step="Classificação"
        action="Ir para a Classificação"
        summary={
          flow &&
          (flow.classifying
            ? `Classificando: ${formatProportion(flow.classifying.done, flow.classifying.total)}`
            : formatCount(flow.waiting, 'foto espera resposta', 'fotos esperam resposta'))
        }
      />

      <DiscardDialog
        open={discarding}
        onOpenChange={setDiscarding}
        onDone={(queueId) => {
          setDiscarding(false)
          setSentQueueId(queueId)
        }}
        onSeeAuto={() => {
          setDiscarding(false)
          setParams({ state: 'auto' }, { replace: true })
        }}
      />
    </div>
  )
}
