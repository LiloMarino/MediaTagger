import { ApplySection } from '@/features/apply/ApplySection'
import { CheckSection } from '@/features/apply/CheckSection'
import { useRuns } from '@/shared/api/history'
import { useCurrentJob } from '@/shared/api/jobs'
import { JobProgressCard } from '@/shared/components/JobProgressCard'

export function ApplyPage() {
  const { data: job } = useCurrentJob()
  const { data: runs } = useRuns()
  // A conferência vale para a última aplicação que terminou e não foi desfeita.
  const hasApplied = (runs ?? []).some(
    (run) => run.kind === 'apply' && run.status !== 'running' && !run.undone,
  )

  return (
    <div className="flex flex-col gap-4">
      {/* Cabeçalho */}
      <div className="flex flex-col gap-1">
        <h1 className="font-heading text-xl font-semibold">Aplicar</h1>
        <p className="text-sm text-muted-foreground">
          Leva para o disco o que a revisão decidiu. A prévia vem antes, e o Histórico desfaz.
        </p>
      </div>

      {/* Progresso do trabalho em curso */}
      {job && <JobProgressCard job={job} />}

      {/* Aplicar */}
      <ApplySection busy={Boolean(job)} />

      {/* Conferir */}
      {hasApplied && <CheckSection />}
    </div>
  )
}
