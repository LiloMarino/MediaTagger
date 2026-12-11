import { useCurrentJob } from '@/api/jobs'
import { JobProgressCard } from '@/pages/JobProgressCard'

import { SidecarsSection } from './SidecarsSection'

export function ApplyPage() {
  const { data: job } = useCurrentJob()

  return (
    <div className="flex flex-col gap-4">
      {/* Cabeçalho */}
      <div className="flex flex-col gap-1">
        <h1 className="font-heading text-xl font-semibold">Aplicar</h1>
        <p className="text-sm text-muted-foreground">
          Leva para o disco o que a revisão decidiu. Cada etapa mostra a prévia antes, e o
          Histórico desfaz.
        </p>
      </div>

      {/* Progresso do trabalho em curso */}
      {job && <JobProgressCard job={job} />}

      {/* Etapas */}
      <SidecarsSection busy={Boolean(job)} />
    </div>
  )
}
