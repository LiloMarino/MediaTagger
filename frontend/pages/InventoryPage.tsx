import { FailuresTable } from '@/features/inventory/FailuresTable'
import { FoldersCard } from '@/features/inventory/FoldersCard'
import { InventorySummaryCard } from '@/features/inventory/InventorySummaryCard'
import { StartInventoryCard } from '@/features/inventory/StartInventoryCard'
import { useConfig } from '@/shared/api/config'
import { useInventorySummary } from '@/shared/api/inventory'
import { useCurrentJob } from '@/shared/api/jobs'
import { JobProgressCard } from '@/shared/components/JobProgressCard'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Skeleton } from '@/shared/components/ui/skeleton'

export function InventoryPage() {
  const { data: job } = useCurrentJob()
  const { data: config } = useConfig()
  const { data: summary, error } = useInventorySummary()

  return (
    <div className="flex flex-col gap-4">
      {/* Cabeçalho */}
      <div className="flex flex-col gap-1">
        <h1 className="font-heading text-xl font-semibold">Entrada</h1>
        <p className="text-sm text-muted-foreground">
          Registra o que chegou na pasta de entrada, para as próximas etapas trabalharem sobre esse
          registro.
        </p>
      </div>

      {/* Progresso do trabalho em curso */}
      {job && <JobProgressCard job={job} />}

      {/* Pastas */}
      {config && (
        <FoldersCard paths={config.config.paths} libraryOptions={config.library_options} />
      )}

      {/* Início do inventário */}
      {config && <StartInventoryCard inbox={config.config.paths.inbox} job={job} />}

      {/* Contagens */}
      {error && (
        <Alert variant="destructive">
          <AlertTitle>Não foi possível ler o inventário</AlertTitle>
          <AlertDescription>{error.message}</AlertDescription>
        </Alert>
      )}
      {!summary && !error && <Skeleton className="h-24 w-full" />}
      {summary && <InventorySummaryCard summary={summary} />}

      {/* Listagem das falhas */}
      {summary && summary.failed > 0 && <FailuresTable running={summary.running} />}
    </div>
  )
}
