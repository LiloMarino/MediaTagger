import { ClassificationSummaryCard } from '@/features/classification/ClassificationSummaryCard'
import { FailuresTable } from '@/features/classification/FailuresTable'
import { JobNoticeAlert } from '@/features/classification/JobNoticeAlert'
import { PendingCleanupAlert } from '@/features/classification/PendingCleanupAlert'
import { PendingDuplicatesAlert } from '@/features/classification/PendingDuplicatesAlert'
import { StartClassificationCard } from '@/features/classification/StartClassificationCard'
import { StopReasonAlert } from '@/features/classification/StopReasonAlert'
import { useClassificationSummary } from '@/shared/api/classification'
import { catalogConfigured, missingCatalogMessage, useConfig } from '@/shared/api/config'
import { useCurrentJob } from '@/shared/api/jobs'
import { StageJobCard } from '@/shared/components/JobProgressCard'
import { ModelInUseCard } from '@/shared/components/ModelInUseCard'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Skeleton } from '@/shared/components/ui/skeleton'

export function ClassificationPage() {
  const { data: job } = useCurrentJob()
  const { data: config } = useConfig()
  const { data: summary, error } = useClassificationSummary()

  return (
    <>
      {/* Progresso do trabalho em curso */}
      <StageJobCard kinds={['classification', 'level_zero', 'level_two']} />

      {/* O que ficou de fora do último lote */}
      {summary?.last_job && <JobNoticeAlert job={summary.last_job} />}

      {/* Por que o último lote parou */}
      {!job && summary?.last_job && <StopReasonAlert job={summary.last_job} />}

      {/* Duplicatas ainda na entrada */}
      {summary && summary.pending_duplicates > 0 && (
        <PendingDuplicatesAlert count={summary.pending_duplicates} />
      )}

      {/* Fotos marcadas na Limpeza */}
      {summary && summary.pending_cleanup > 0 && (
        <PendingCleanupAlert count={summary.pending_cleanup} />
      )}

      {/* Modelo em uso */}
      <ModelInUseCard />

      {/* Início do lote */}
      {config && summary && (
        <StartClassificationCard
          limits={config.config.classification}
          blockedReason={
            catalogConfigured(config.config) ? null : missingCatalogMessage(config.config)
          }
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

      {/* Listagem das falhas */}
      {summary && summary.failed > 0 && (
        <FailuresTable running={summary.last_job?.status === 'running'} />
      )}
    </>
  )
}
