import type { ClassificationSummary } from '@/shared/api/classification'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'

type StopReasonAlertProps = {
  job: NonNullable<ClassificationSummary['last_job']>
}

// A fase em que o lote pergunta ao modelo, depois do preparo das fotos parecidas.
const ANSWER_PHASE = 'Classificando os grupos'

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
  // Nas fases de preparo (modelo e índice das fotos parecidas) o contador não é de respostas.
  const answering = job.phase === null || job.phase === 'Eventos' || job.phase === ANSWER_PHASE

  return (
    <Alert>
      <AlertTitle>O último lote parou</AlertTitle>
      <AlertDescription>
        {job.stop_reason} Rodar de novo continua de onde parou
        {answering ? `: ${job.done} de ${job.total} ${unit} tinham resposta.` : '.'}
      </AlertDescription>
    </Alert>
  )
}
