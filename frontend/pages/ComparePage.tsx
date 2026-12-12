import { Link, Navigate, useParams } from 'react-router'

import { useRunReport } from '@/features/evaluation/api'
import { ReportSections } from '@/features/evaluation/ReportSections'
import { RunSummaryCard } from '@/features/evaluation/RunSummaryCard'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import { Skeleton } from '@/shared/components/ui/skeleton'

function Comparison({ firstId, secondId }: { firstId: number; secondId: number }) {
  const first = useRunReport(firstId)
  const second = useRunReport(secondId)

  const error = first.error ?? second.error
  if (error) {
    return (
      <Alert variant="destructive">
        <AlertTitle>Não foi possível abrir as rodadas</AlertTitle>
        <AlertDescription>{error.message}</AlertDescription>
      </Alert>
    )
  }
  if (!first.data || !second.data) return <Skeleton className="h-96 w-full" />

  return (
    <>
      {/* O que explica cada rodada */}
      <div className="grid gap-4 sm:grid-cols-2">
        <RunSummaryCard run={first.data.run} />
        <RunSummaryCard run={second.data.run} />
      </div>
      <ReportSections runs={[first.data, second.data]} />
    </>
  )
}

export function ComparePage() {
  const { firstId, secondId } = useParams()
  const first = Number(firstId)
  const second = Number(secondId)
  if (!Number.isInteger(first) || !Number.isInteger(second) || first === second) {
    return <Navigate to="/classification/evaluation" replace />
  }

  return (
    <div className="flex flex-col gap-4">
      {/* Cabeçalho */}
      <div className="flex items-center justify-between gap-4">
        <h1 className="font-heading text-xl font-semibold">
          Comparação: rodadas {first} e {second}
        </h1>
        <Button
          variant="outline"
          nativeButton={false}
          render={<Link to="/classification/evaluation" />}
        >
          Voltar às rodadas
        </Button>
      </div>
      <Comparison firstId={first} secondId={second} />
    </div>
  )
}
