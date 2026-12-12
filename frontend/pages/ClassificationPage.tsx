import { ClassificationSummaryCard } from '@/features/classification/ClassificationSummaryCard'
import { EventsCard } from '@/features/classification/EventsCard'
import { FailuresTable } from '@/features/classification/FailuresTable'
import { PendingDuplicatesAlert } from '@/features/classification/PendingDuplicatesAlert'
import { StartClassificationCard } from '@/features/classification/StartClassificationCard'
import { StopReasonAlert } from '@/features/classification/StopReasonAlert'
import { useClassificationSummary } from '@/shared/api/classification'
import { useConfig } from '@/shared/api/config'
import { useCurrentJob } from '@/shared/api/jobs'
import { JobProgressCard } from '@/shared/components/JobProgressCard'
import { ModelInUseCard } from '@/shared/components/ModelInUseCard'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Skeleton } from '@/shared/components/ui/skeleton'

export function ClassificationPage() {
  const { data: job } = useCurrentJob()
  const { data: config } = useConfig()
  const { data: summary, error } = useClassificationSummary()

  return (
    <div className="flex flex-col gap-4">
      {/* Cabeçalho */}
      <div className="flex flex-col gap-1">
        <h1 className="font-heading text-xl font-semibold">Classificação</h1>
        <p className="text-sm text-muted-foreground">
          O modelo de visão responde a cada foto do inventário que ainda não tem resposta. Cada
          resposta fica guardada assim que chega.
        </p>
      </div>

      {/* Progresso do trabalho em curso */}
      {job && <JobProgressCard job={job} />}

      {/* Por que o último lote parou */}
      {!job && summary?.last_job && <StopReasonAlert job={summary.last_job} />}

      {/* Duplicatas ainda na entrada */}
      {summary && summary.pending_duplicates > 0 && (
        <PendingDuplicatesAlert count={summary.pending_duplicates} />
      )}

      {/* Modelo e prompt em uso */}
      <ModelInUseCard />

      {/* Início do lote */}
      {config && summary && (
        <StartClassificationCard
          limits={config.config.classification}
          digikamDatabase={config.config.digikam.database}
          eventsBranch={config.config.events.branch}
          summary={summary}
          job={job}
        />
      )}

      {/* Contagens */}
      {error && (
        <Alert variant="destructive">
          <AlertTitle>Não foi possível ler a classificação</AlertTitle>
          <AlertDescription>{error.message}</AlertDescription>
        </Alert>
      )}
      {!summary && !error && <Skeleton className="h-40 w-full" />}
      {summary && <ClassificationSummaryCard summary={summary} />}

      {/* Eventos */}
      {config && summary && (
        <EventsCard
          branch={config.config.events.branch}
          digikamDatabase={config.config.digikam.database}
          running={summary.last_job?.status === 'running'}
        />
      )}

      {/* Listagem das falhas */}
      {summary && summary.failed > 0 && (
        <FailuresTable running={summary.last_job?.status === 'running'} />
      )}
    </div>
  )
}
