import { useEffect, useState } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router'

import { useCalculateSignals, useCleanupSummary, useRemark } from '@/features/cleanup/api'
import { CleanupGrid } from '@/features/cleanup/CleanupGrid'
import { CleanupLimitsCard } from '@/features/cleanup/CleanupLimitsCard'
import { CleanupTabs } from '@/features/cleanup/CleanupTabs'
import { DiscardDialog } from '@/features/cleanup/DiscardDialog'
import { parseTab } from '@/features/cleanup/labels'
import { TrashSummary } from '@/features/cleanup/TrashSummary'
import { useConfig } from '@/shared/api/config'
import { useFlow } from '@/shared/api/flow'
import { useCurrentJob } from '@/shared/api/jobs'
import { StageJobCard } from '@/shared/components/JobProgressCard'
import { NextStepCard } from '@/shared/components/NextStepCard'
import { PageHeader } from '@/shared/components/PageHeader'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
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
  // A revisão uma a uma volta para cá com o descarte já feito.
  const location = useLocation()
  const [discarded, setDiscarded] = useState(location.state?.discarded === true)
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
      {discarded && !job && (
        <Alert>
          <AlertTitle>Descarte concluído</AlertTitle>
          <AlertDescription>
            O relatório e o botão de desfazer estão no Histórico.
            <Button variant="link" nativeButton={false} render={<Link to="/history" />}>
              Abrir o Histórico
            </Button>
          </AlertDescription>
        </Alert>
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
        onDone={() => {
          setDiscarding(false)
          setDiscarded(true)
        }}
      />
    </div>
  )
}
