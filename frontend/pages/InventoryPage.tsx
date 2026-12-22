import { FailuresTable } from '@/features/inventory/FailuresTable'
import { FoldersCard } from '@/features/inventory/FoldersCard'
import { HdCard } from '@/features/inventory/HdCard'
import { HdFailuresTable } from '@/features/inventory/HdFailuresTable'
import { HdReportCard } from '@/features/inventory/HdReportCard'
import { InventorySummaryCard } from '@/features/inventory/InventorySummaryCard'
import { StartInventoryCard } from '@/features/inventory/StartInventoryCard'
import { useConfig } from '@/shared/api/config'
import { useHdSummary } from '@/shared/api/hd'
import { useInventorySummary } from '@/shared/api/inventory'
import { useCurrentJob } from '@/shared/api/jobs'
import { StageJobCard } from '@/shared/components/JobProgressCard'
import { PageHeader } from '@/shared/components/PageHeader'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Skeleton } from '@/shared/components/ui/skeleton'

export function InventoryPage() {
  const { data: job } = useCurrentJob()
  const { data: config } = useConfig()
  const { data: summary, error } = useInventorySummary()
  const { data: hdSummary, error: hdError } = useHdSummary()
  const hdHasFailures =
    hdSummary !== undefined &&
    hdSummary.media.failed + hdSummary.failed_folders + hdSummary.failed_entries > 0

  return (
    <div className="flex flex-col gap-4">
      {/* Cabeçalho */}
      <PageHeader
        title="Entrada"
        description="Registra o que chegou na pasta de entrada, para as próximas etapas trabalharem sobre esse registro."
      />

      {/* Progresso do trabalho em curso */}
      <StageJobCard kinds={['inventory', 'hd_inventory']} />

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

      {/* HD: origem própria, só lida */}
      {config && <HdCard hd={config.config.hd} job={job} />}
      {hdError && (
        <Alert variant="destructive">
          <AlertTitle>Não foi possível ler o relatório do HD</AlertTitle>
          <AlertDescription>{hdError.message}</AlertDescription>
        </Alert>
      )}
      {hdSummary && config && config.config.hd.source !== '' && (
        <HdReportCard summary={hdSummary} />
      )}
      {hdSummary && hdHasFailures && <HdFailuresTable running={hdSummary.running} />}
    </div>
  )
}
