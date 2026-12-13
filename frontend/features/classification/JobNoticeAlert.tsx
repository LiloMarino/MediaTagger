import type { ClassificationSummary } from '@/shared/api/classification'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'

type JobNoticeAlertProps = {
  job: NonNullable<ClassificationSummary['last_job']>
}

// O que ficou de fora do lote sem impedir que ele terminasse (as fotos parecidas, por exemplo).
export function JobNoticeAlert({ job }: JobNoticeAlertProps) {
  if (!job.notice) return null

  return (
    <Alert variant="warning">
      <AlertTitle>Um sinal ficou de fora do lote</AlertTitle>
      <AlertDescription>{job.notice}</AlertDescription>
    </Alert>
  )
}
