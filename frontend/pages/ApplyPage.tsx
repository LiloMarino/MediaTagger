import { ApplySection } from '@/features/apply/ApplySection'
import { CheckSection } from '@/features/apply/CheckSection'
import { useLibraryMode } from '@/shared/api/config'
import { useRuns } from '@/shared/api/history'
import { useCurrentJob } from '@/shared/api/jobs'
import { StageJobCard } from '@/shared/components/JobProgressCard'
import { PageHeader } from '@/shared/components/PageHeader'

export function ApplyPage() {
  const { data: job } = useCurrentJob()
  const { data: runs } = useRuns()
  const mode = useLibraryMode()
  // A conferência vale para a última aplicação que terminou e não foi desfeita.
  const hasApplied = (runs ?? []).some(
    (run) => run.kind === 'apply' && run.status !== 'running' && !run.undone,
  )

  return (
    <div className="flex flex-col gap-4">
      {/* Cabeçalho */}
      <PageHeader
        title="Aplicar"
        description="Leva para o disco o que a revisão decidiu. A prévia vem antes, e o Histórico desfaz."
      />

      {/* Progresso do trabalho em curso */}
      <StageJobCard kinds={['apply']} />

      {/* Aplicar */}
      <ApplySection busy={Boolean(job)} />

      {/* Conferir: sem o digiKam, não há onde conferir */}
      {hasApplied && mode === 'digikam' && <CheckSection />}
    </div>
  )
}
