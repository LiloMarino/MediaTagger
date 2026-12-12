import type { ClassificationSummary } from '@/shared/api/classification'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'

type StopReasonAlertProps = {
  job: NonNullable<ClassificationSummary['last_job']>
}

// Por que o último lote terminou antes de acabar a fila: o limite ou o horário que ele atingiu.
export function StopReasonAlert({ job }: StopReasonAlertProps) {
  if (job.status === 'failed') {
    return (
      <Alert variant="destructive">
        <AlertTitle>O último lote falhou</AlertTitle>
        <AlertDescription>{job.error}</AlertDescription>
      </Alert>
    )
  }
  if (!job.stop_reason) return null

  const unit = job.phase === 'Eventos' ? 'eventos' : 'fotos'

  return (
    <Alert>
      <AlertTitle>O último lote parou</AlertTitle>
      <AlertDescription>
        {job.stop_reason} Rodar de novo continua de onde parou: {job.done} de {job.total} {unit}{' '}
        tinham resposta.
      </AlertDescription>
    </Alert>
  )
}
