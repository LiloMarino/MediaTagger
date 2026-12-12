import { Link, Navigate, useParams } from 'react-router'

import { useRunReport } from '@/features/evaluation/api'
import { ReportSections } from '@/features/evaluation/ReportSections'
import { RunSummaryCard } from '@/features/evaluation/RunSummaryCard'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import { Skeleton } from '@/shared/components/ui/skeleton'

// A rota entrega o número já validado; a página só consulta e mostra.
function RunReport({ runId }: { runId: number }) {
  const { data, error } = useRunReport(runId)

  if (error) {
    return (
      <Alert variant="destructive">
        <AlertTitle>Não foi possível abrir a rodada</AlertTitle>
        <AlertDescription>{error.message}</AlertDescription>
      </Alert>
    )
  }
  if (!data) return <Skeleton className="h-96 w-full" />

  return (
    <>
      <RunSummaryCard run={data.run} />
      <ReportSections runs={[data]} />
    </>
  )
}

export function RunReportPage() {
  const { runId } = useParams()
  const id = Number(runId)
  if (!Number.isInteger(id)) return <Navigate to="/classification/evaluation" replace />

  return (
    <div className="flex flex-col gap-4">
      {/* Cabeçalho */}
      <div className="flex items-center justify-between gap-4">
        <h1 className="font-heading text-xl font-semibold">Relatório da rodada {id}</h1>
        <Button
          variant="outline"
          nativeButton={false}
          render={<Link to="/classification/evaluation" />}
        >
          Voltar às rodadas
        </Button>
      </div>
      <RunReport runId={id} />
    </div>
  )
}
