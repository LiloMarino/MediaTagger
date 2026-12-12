import { RunCard } from '@/features/history/RunCard'
import { useRuns } from '@/shared/api/history'
import { useCurrentJob } from '@/shared/api/jobs'
import { JobProgressCard } from '@/shared/components/JobProgressCard'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Skeleton } from '@/shared/components/ui/skeleton'

export function HistoryPage() {
  const { data: job } = useCurrentJob()
  const { data: runs, error } = useRuns()

  return (
    <div className="flex flex-col gap-4">
      {/* Cabeçalho */}
      <div className="flex flex-col gap-1">
        <h1 className="font-heading text-xl font-semibold">Histórico</h1>
        <p className="text-sm text-muted-foreground">
          As execuções que moveram arquivos, da mais nova para a mais antiga. Cada uma pode ser
          desfeita por inteiro, a partir do diário.
        </p>
      </div>

      {/* Progresso do trabalho em curso */}
      {job && <JobProgressCard job={job} />}

      {/* Execuções */}
      {error && (
        <Alert variant="destructive">
          <AlertTitle>Não foi possível ler o histórico</AlertTitle>
          <AlertDescription>{error.message}</AlertDescription>
        </Alert>
      )}
      {!runs && !error && <Skeleton className="h-24 w-full" />}
      {runs?.length === 0 && (
        <p className="text-sm text-muted-foreground">Nenhuma execução ainda.</p>
      )}
      {runs?.map((run) => (
        <RunCard key={run.id} run={run} />
      ))}
    </div>
  )
}
