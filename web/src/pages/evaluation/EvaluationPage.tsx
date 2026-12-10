import { useCurrentJob } from '@/api/jobs'
import { useRuns } from '@/api/evaluation'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Skeleton } from '@/components/ui/skeleton'

import { JobProgressCard } from '@/pages/JobProgressCard'
import { RunsTable } from './RunsTable'
import { StartRunCard } from './StartRunCard'

export function EvaluationPage() {
  const { data: job } = useCurrentJob()
  const { data: runs, error } = useRuns()

  return (
    <div className="flex flex-col gap-4">
      {/* Cabeçalho */}
      <div className="flex flex-col gap-1">
        <h1 className="font-heading text-xl font-semibold">Avaliação</h1>
        <p className="text-sm text-muted-foreground">
          Mede o quanto o modelo acerta as tags de fotos que o acervo já rotulou, antes de você
          confiar nele.
        </p>
      </div>

      {/* Progresso do trabalho em curso */}
      {job && <JobProgressCard job={job} />}

      {/* Início de uma rodada */}
      <StartRunCard job={job} />

      {/* Lista das rodadas */}
      {error && (
        <Alert variant="destructive">
          <AlertTitle>Não foi possível listar as rodadas</AlertTitle>
          <AlertDescription>{error.message}</AlertDescription>
        </Alert>
      )}
      {!runs && !error && <Skeleton className="h-40 w-full" />}
      {runs && runs.length > 0 && <RunsTable runs={runs} busy={job != null} />}
    </div>
  )
}
