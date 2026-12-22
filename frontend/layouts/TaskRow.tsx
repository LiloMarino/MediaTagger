import { Link } from 'react-router'

import { useStartClassification } from '@/shared/api/classification'
import { useConfig } from '@/shared/api/config'
import { useResumeRun } from '@/shared/api/evaluation'
import { useStartHdInventory } from '@/shared/api/hd'
import { useStartInventory } from '@/shared/api/inventory'
import { type JobInfo, useRemoveQueuedJob, useStopJob } from '@/shared/api/jobs'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import { Progress } from '@/shared/components/ui/progress'
import { formatDateTimeShort, formatDuration, formatNumber, formatPace } from '@/shared/lib/format'
import { JOB_COPY, JOB_STATUS_BADGES } from '@/shared/lib/jobCopy'

// Quanto falta e o ritmo: "~12 min · 3,2 s por foto"; antes das primeiras unidades, o aviso de
// que a conta ainda não existe.
function remainingText(job: JobInfo, unit: string) {
  if (job.seconds_remaining === null || job.seconds_per_item === null) return 'calculando o tempo…'
  return `${formatDuration(job.seconds_remaining)} · ${formatPace(job.seconds_per_item, unit)}`
}

function ResumeInventoryButton() {
  const start = useStartInventory()
  return (
    <Button size="sm" variant="outline" disabled={start.isPending} onClick={() => start.mutate()}>
      Retomar
    </Button>
  )
}

function ResumeHdInventoryButton() {
  const start = useStartHdInventory()
  return (
    <Button size="sm" variant="outline" disabled={start.isPending} onClick={() => start.mutate()}>
      Retomar
    </Button>
  )
}

// O nível 0 retoma sozinho: não usa o modelo nem os limites do lote.
function ResumeLevelZeroButton() {
  const start = useStartClassification()
  return (
    <Button
      size="sm"
      variant="outline"
      disabled={start.isPending}
      onClick={() =>
        start.mutate({ mode: 'level_zero', max_items: null, stop_at: null, retry_failures: false })
      }
    >
      Retomar
    </Button>
  )
}

// O lote retoma com os últimos limites guardados na configuração.
function ResumeClassificationButton() {
  const { data: config } = useConfig()
  const start = useStartClassification()
  return (
    <Button
      size="sm"
      variant="outline"
      disabled={!config || start.isPending}
      onClick={() =>
        config &&
        start.mutate({
          mode: 'model',
          max_items: config.config.classification.max_items,
          stop_at: config.config.classification.stop_at,
          retry_failures: false,
        })
      }
    >
      Retomar
    </Button>
  )
}

// O nível 2 retoma com os últimos limites guardados na configuração.
function ResumeLevelTwoButton() {
  const { data: config } = useConfig()
  const start = useStartClassification()
  return (
    <Button
      size="sm"
      variant="outline"
      disabled={!config || start.isPending}
      onClick={() =>
        config &&
        start.mutate({
          mode: 'level_two',
          max_items: config.config.classification.max_items,
          stop_at: config.config.classification.stop_at,
          retry_failures: false,
        })
      }
    >
      Retomar
    </Button>
  )
}

function ResumeEvaluationButton({ runId }: { runId: number }) {
  const resume = useResumeRun()
  return (
    <Button
      size="sm"
      variant="outline"
      disabled={resume.isPending}
      onClick={() => resume.mutate(runId)}
    >
      Retomar
    </Button>
  )
}

// Inventários, classificação e rodada retomam daqui; o resto confirma de novo a prévia na própria
// tela.
function ResumeButton({ job }: { job: JobInfo }) {
  if (job.kind === 'inventory') return <ResumeInventoryButton />
  if (job.kind === 'hd_inventory') return <ResumeHdInventoryButton />
  if (job.kind === 'classification') return <ResumeClassificationButton />
  if (job.kind === 'level_zero') return <ResumeLevelZeroButton />
  if (job.kind === 'level_two') return <ResumeLevelTwoButton />
  if (job.kind === 'evaluation' && job.subject_id !== null) {
    return <ResumeEvaluationButton runId={job.subject_id} />
  }
  return null
}

type TaskRowProps = {
  job: JobInfo
  // Só a tarefa mais recente de cada tipo e assunto oferece retomar.
  canResume: boolean
  onNavigate: () => void
}

// Uma tarefa no painel: o nome, o andamento e o que se pode fazer com ela naquele estado.
export function TaskRow({ job, canResume, onNavigate }: TaskRowProps) {
  const stop = useStopJob()
  const remove = useRemoveQueuedJob()
  const copy = JOB_COPY[job.kind]
  const badge = JOB_STATUS_BADGES[job.status]
  const ended = job.status !== 'queued' && job.status !== 'running'
  const resumableKind =
    job.kind === 'inventory' ||
    job.kind === 'hd_inventory' ||
    job.kind === 'classification' ||
    job.kind === 'level_zero' ||
    job.kind === 'level_two' ||
    job.kind === 'evaluation'
  const unfinished = job.status === 'stopped' || job.status === 'interrupted'
  const message = job.error ?? job.stop_reason ?? job.notice

  return (
    <li className="flex flex-col gap-2 rounded-lg border p-3">
      {/* Nome e estado */}
      <div className="flex items-center justify-between gap-2">
        <span className="font-medium">{copy.title}</span>
        <Badge variant={badge.variant}>{badge.label}</Badge>
      </div>

      {/* Andamento */}
      {job.total !== null && (
        <>
          <Progress
            value={(job.done / Math.max(job.total, 1)) * 100}
            variant={job.status === 'running' ? 'selection' : 'default'}
          />
          <p className="text-xs text-muted-foreground tabular-nums">
            {formatNumber(job.done)} de {formatNumber(job.total)}
            {job.phase && ` · fase: ${job.phase}`}
            {job.status === 'running' && ` · ${remainingText(job, copy.unit)}`}
          </p>
        </>
      )}
      {job.status === 'queued' && (
        <p className="text-xs text-muted-foreground">Começa quando a anterior terminar.</p>
      )}
      {message && <p className="text-sm text-muted-foreground">{message}</p>}
      {ended && job.finished_at && (
        <p className="text-xs text-muted-foreground">{formatDateTimeShort(job.finished_at)}</p>
      )}
      {ended && unfinished && !resumableKind && (
        <p className="text-xs text-muted-foreground">
          O que sobrou segue na prévia da tela: confirme-a de novo para continuar.
        </p>
      )}

      {/* Ações */}
      <div className="flex flex-wrap items-center gap-2">
        {job.status === 'running' && (
          <Button
            size="sm"
            variant="destructive"
            disabled={stop.isPending || stop.isSuccess}
            onClick={() => stop.mutate()}
          >
            {stop.isSuccess ? 'Parando…' : 'Parar'}
          </Button>
        )}
        {job.status === 'queued' && job.queue_id !== null && (
          <Button
            size="sm"
            variant="outline"
            disabled={remove.isPending}
            onClick={() => job.queue_id !== null && remove.mutate(job.queue_id)}
          >
            Tirar da fila
          </Button>
        )}
        {ended && unfinished && canResume && <ResumeButton job={job} />}
        <Button
          size="sm"
          variant="link"
          nativeButton={false}
          render={<Link to={copy.route} onClick={onNavigate} />}
        >
          Abrir a tela
        </Button>
      </div>
      {(stop.error ?? remove.error) && (
        <p className="text-sm text-destructive">{(stop.error ?? remove.error)?.message}</p>
      )}
    </li>
  )
}
