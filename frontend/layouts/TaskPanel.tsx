import { ListChecksIcon, LoaderCircleIcon } from 'lucide-react'
import { useState } from 'react'

import { type JobInfo, useJobs } from '@/shared/api/jobs'
import { Button } from '@/shared/components/ui/button'
import { Progress } from '@/shared/components/ui/progress'
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from '@/shared/components/ui/sheet'
import { formatDuration, formatPercent } from '@/shared/lib/format'
import { JOB_COPY } from '@/shared/lib/jobCopy'

import { TaskRow } from './TaskRow'

// O que o chip diz do andamento: "37% · ~12 min"; sem o tempo ainda, só a porcentagem.
function chipProgress(job: JobInfo) {
  if (job.total === null) return null
  const percent = formatPercent(job.done, Math.max(job.total, 1))
  return job.seconds_remaining === null
    ? percent
    : `${percent} · ${formatDuration(job.seconds_remaining)}`
}

type TaskSectionProps = { title: string; children: React.ReactNode }

function TaskSection({ title, children }: TaskSectionProps) {
  return (
    <section className="flex flex-col gap-2">
      <h3 className="text-xs font-medium tracking-wide text-muted-foreground uppercase">{title}</h3>
      <ul className="flex flex-col gap-2">{children}</ul>
    </section>
  )
}

// O chip da barra de cima e o painel que ele abre: a tarefa que roda, a fila na ordem e as últimas
// que terminaram nesta sessão. Sem nenhuma, o chip some.
export function TaskPanel() {
  const { data: overview } = useJobs()
  const [open, setOpen] = useState(false)

  if (!overview) return null
  const { running, queued, recent } = overview
  if (!running && queued.length === 0 && recent.length === 0) return null

  // Retomar vale para a tarefa mais recente de cada tipo e assunto, e só se nada igual espera ou roda.
  const sameTask = (a: JobInfo, b: JobInfo) => a.kind === b.kind && a.subject_id === b.subject_id
  const active = [running, ...queued].filter((job) => job !== null)
  const canResume = (job: JobInfo) =>
    !active.some((other) => sameTask(other, job)) && recent.find((r) => sameTask(r, job)) === job

  const progress = running ? chipProgress(running) : null

  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetTrigger
        render={<Button variant="outline" size="pill" aria-label="Painel de tarefas" />}
      >
        {running ? (
          <>
            <LoaderCircleIcon className="animate-spin text-selection" />
            <span>{JOB_COPY[running.kind].shortName}</span>
            {running.total !== null && (
              <Progress
                className="w-14"
                variant="selection"
                value={(running.done / Math.max(running.total, 1)) * 100}
              />
            )}
            {progress && <span className="text-muted-foreground tabular-nums">{progress}</span>}
            {queued.length > 0 && (
              <span className="text-muted-foreground tabular-nums">+{queued.length}</span>
            )}
          </>
        ) : (
          <>
            <ListChecksIcon />
            <span>{queued.length > 0 ? `Na fila: ${queued.length}` : 'Tarefas'}</span>
          </>
        )}
      </SheetTrigger>

      <SheetContent>
        <SheetHeader>
          <SheetTitle>Tarefas</SheetTitle>
          <SheetDescription>
            Rodam uma por vez, na ordem. A fila vale até fechar o app.
          </SheetDescription>
        </SheetHeader>
        <div className="flex flex-col gap-5 overflow-y-auto px-4 pb-4">
          {running && (
            <TaskSection title="Em andamento">
              <TaskRow job={running} canResume={false} onNavigate={() => setOpen(false)} />
            </TaskSection>
          )}
          {queued.length > 0 && (
            <TaskSection title="Na fila">
              {queued.map((job) => (
                <TaskRow
                  key={job.queue_id}
                  job={job}
                  canResume={false}
                  onNavigate={() => setOpen(false)}
                />
              ))}
            </TaskSection>
          )}
          {recent.length > 0 && (
            <TaskSection title="Terminadas nesta sessão">
              {recent.map((job) => (
                <TaskRow
                  key={`${job.started_at}-${job.kind}-${job.id}`}
                  job={job}
                  canResume={canResume(job)}
                  onNavigate={() => setOpen(false)}
                />
              ))}
            </TaskSection>
          )}
        </div>
      </SheetContent>
    </Sheet>
  )
}
