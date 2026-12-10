import { Link, Navigate, useParams } from 'react-router'

import { useRunReport } from '@/api/evaluation'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'

import { ReportSections } from './ReportSections'
import { RunSummaryCard } from './RunSummaryCard'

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
    return <Navigate to="/evaluation" replace />
  }

  return (
    <div className="flex flex-col gap-4">
      {/* Cabeçalho */}
      <div className="flex items-center justify-between gap-4">
        <h1 className="font-heading text-xl font-semibold">
          Comparação: rodadas {first} e {second}
        </h1>
        <Button variant="outline" nativeButton={false} render={<Link to="/evaluation" />}>
          Voltar às rodadas
        </Button>
      </div>
      <Comparison firstId={first} secondId={second} />
    </div>
  )
}
