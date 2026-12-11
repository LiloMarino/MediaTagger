import { useRunReport } from '@/api/history'
import type { JournalRunInfo } from '@/api/history'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'

const OPERATION_STATUS = {
  skipped: { label: 'Pulada', variant: 'warning' },
  failed: { label: 'Falhou', variant: 'destructive' },
  pending: { label: 'Pendente', variant: 'secondary' },
  done: { label: 'Feita', variant: 'success' },
} as const

type RunReportTableProps = {
  runId: JournalRunInfo['id']
}

// O relatório de uma execução: as operações puladas, as que falharam e as que ficaram pendentes,
// cada uma com o motivo.
export function RunReportTable({ runId }: RunReportTableProps) {
  const { data: report, error } = useRunReport(runId)

  if (error) {
    return (
      <Alert variant="destructive">
        <AlertDescription>{error.message}</AlertDescription>
      </Alert>
    )
  }
  if (!report) return <Skeleton className="h-16 w-full" />
  if (report.issues.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">Nenhuma operação pulada ou com falha.</p>
    )
  }

  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Arquivo</TableHead>
          <TableHead>Estado</TableHead>
          <TableHead>Motivo</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {report.issues.map((issue) => {
          const status = OPERATION_STATUS[issue.status]
          return (
            <TableRow key={issue.id}>
              <TableCell className="break-all whitespace-normal">
                {issue.source}
                {issue.role === 'sidecar' && ' (sidecar)'}
              </TableCell>
              <TableCell>
                <Badge variant={status.variant}>{status.label}</Badge>
              </TableCell>
              <TableCell className="whitespace-normal">
                {issue.reason ?? 'Começou e não terminou: o desfazer confere o disco.'}
              </TableCell>
            </TableRow>
          )
        })}
      </TableBody>
    </Table>
  )
}
