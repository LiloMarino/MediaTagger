import { useEvaluationReadiness, useRuns } from '@/features/evaluation/api'
import { DiscoveryCard } from '@/features/evaluation/DiscoveryCard'
import { GroupingCutoffsCard } from '@/features/evaluation/GroupingCutoffsCard'
import { RunsTable } from '@/features/evaluation/RunsTable'
import { StartRunCard } from '@/features/evaluation/StartRunCard'
import { useCurrentJob } from '@/shared/api/jobs'
import { StageJobCard } from '@/shared/components/JobProgressCard'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Skeleton } from '@/shared/components/ui/skeleton'

export function EvaluationPage() {
  const { data: job } = useCurrentJob()
  const { data: runs, error } = useRuns()
  const { data: readiness } = useEvaluationReadiness()

  return (
    <div className="flex flex-col gap-4">
      {/* Apresentação */}
      <p className="text-sm text-muted-foreground">
        Mede o quanto o modelo acerta as tags de fotos que o acervo já rotulou, antes de você
        confiar nele.
      </p>

      {/* Progresso do trabalho em curso */}
      <StageJobCard kinds={['evaluation', 'discovery_eval']} />

      {/* Início de uma rodada: sem fotos rotuladas, um aviso no lugar */}
      {readiness?.ready === false ? (
        <Alert>
          <AlertTitle>Medir acerto fica para depois</AlertTitle>
          <AlertDescription>{readiness.message}</AlertDescription>
        </Alert>
      ) : (
        <StartRunCard job={job} />
      )}

      {/* Lista das rodadas */}
      {error && (
        <Alert variant="destructive">
          <AlertTitle>Não foi possível listar as rodadas</AlertTitle>
          <AlertDescription>{error.message}</AlertDescription>
        </Alert>
      )}
      {!runs && !error && <Skeleton className="h-40 w-full" />}
      {runs && runs.length > 0 && <RunsTable runs={runs} />}

      {/* Corte do agrupamento pela imagem */}
      <GroupingCutoffsCard />

      {/* Descoberta de categorias pelos nomes dos grupos sem tag */}
      <DiscoveryCard job={job} />
    </div>
  )
}
