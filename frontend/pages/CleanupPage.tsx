import { useEffect, useState } from 'react'
import { Link } from 'react-router'

import { useCalculateSignals, useCleanupSummary, useRemark } from '@/features/cleanup/api'
import { BlurLimitCard } from '@/features/cleanup/BlurLimitCard'
import { CleanupGrid } from '@/features/cleanup/CleanupGrid'
import { DiscardDialog } from '@/features/cleanup/DiscardDialog'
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
  const [discarded, setDiscarded] = useState(false)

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
        description="Etapa opcional: prints e fotos tremidas chegam sugeridos para descarte."
        back={{ to: '/duplicates', label: 'Duplicatas' }}
      />

      {/* Limite de nitidez */}
      {config && (
        <BlurLimitCard
          blurLimit={config.config.cleanup.blur_limit}
          onRemark={() => remark.mutate()}
          remarkDisabled={remark.isPending || !!job}
          remarking={remark.isPending}
        />
      )}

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

      {/* Grade por dia */}
      {!summary && <Skeleton className="h-40 w-full" />}
      {summary && config && (
        <CleanupGrid
          summary={summary}
          blurLimit={config.config.cleanup.blur_limit}
          busy={!!job}
          onDiscardMarked={() => setDiscarding(true)}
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
