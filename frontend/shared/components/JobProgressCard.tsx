import { type JobInfo, useCurrentJob, useStopJob, useUnstartedJob } from '@/shared/api/jobs'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'
import { Progress } from '@/shared/components/ui/progress'
import { formatDuration, formatNumber, formatPace } from '@/shared/lib/format'
import { JOB_COPY, JOB_STATUS_BADGES } from '@/shared/lib/jobCopy'

type JobProgressCardProps = {
  job: JobInfo
}

// A tarefa da etapa: a fase (nas que a têm), "37 de 200", o tempo que falta e o botão que a para
// depois da unidade em andamento. A que terminou sem rodar mostra só o motivo.
export function JobProgressCard({ job }: JobProgressCardProps) {
  const stop = useStopJob()
  const copy = JOB_COPY[job.kind]
  const running = job.status === 'running'
  const badge = JOB_STATUS_BADGES[job.status]
  const message = job.error ?? job.stop_reason

  if (!running) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>{copy.shortName}</CardTitle>
          {message && <CardDescription>{message}</CardDescription>}
          <CardAction>
            <Badge variant={badge.variant}>{badge.label}</Badge>
          </CardAction>
        </CardHeader>
      </Card>
    )
  }

  const total = job.total ?? 0

  return (
    <Card>
      <CardHeader>
        <CardTitle>
          {copy.title}: {formatNumber(job.done)} de {formatNumber(total)}
        </CardTitle>
        <CardDescription>{stop.isSuccess ? copy.stopping : copy.running}</CardDescription>
        <CardAction>
          <Button
            variant="destructive"
            disabled={stop.isPending || stop.isSuccess}
            onClick={() => stop.mutate()}
          >
            Parar
          </Button>
        </CardAction>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {job.phase && (
          <Badge variant="secondary" className="self-start">
            Fase: {job.phase}
          </Badge>
        )}
        <Progress value={(job.done / Math.max(total, 1)) * 100} variant="selection" />
        <p className="text-sm text-muted-foreground tabular-nums">
          {job.seconds_remaining !== null && job.seconds_per_item !== null
            ? `${formatDuration(job.seconds_remaining)} · ${formatPace(job.seconds_per_item, copy.unit)}`
            : 'Calculando o tempo que falta…'}
        </p>
        {job.stop_reason && <p className="text-sm text-muted-foreground">{job.stop_reason}</p>}
        {stop.error && (
          <Alert variant="destructive">
            <AlertTitle>Não foi possível parar</AlertTitle>
            <AlertDescription>{stop.error.message}</AlertDescription>
          </Alert>
        )}
      </CardContent>
    </Card>
  )
}

type StageJobCardProps = {
  // Os tipos de tarefa que esta etapa dispara.
  kinds: JobInfo['kind'][]
}

// O card da etapa: a tarefa que roda (de qualquer tipo) ou, sem nenhuma, o motivo de a última
// da etapa não ter rodado.
export function StageJobCard({ kinds }: StageJobCardProps) {
  const { data: job } = useCurrentJob()
  const { data: notice } = useUnstartedJob(kinds)

  const shown = job ?? notice
  return shown ? <JobProgressCard job={shown} /> : null
}
