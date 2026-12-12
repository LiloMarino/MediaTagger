import { useRunReport } from '@/shared/api/history'
import type { JournalRunInfo } from '@/shared/api/history'
import { Alert, AlertDescription } from '@/shared/components/ui/alert'
import { Badge } from '@/shared/components/ui/badge'
import { Skeleton } from '@/shared/components/ui/skeleton'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/shared/components/ui/table'
import { ROLE_SUFFIX } from '@/shared/lib/operationRole'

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
// cada uma com o motivo, e, na aplicação da revisão, os sidecars gravados e as mídias levadas ao
// destino com o resultado de cada um.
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
  const rows = [...report.issues, ...report.written, ...report.moved].sort(
    (first, second) => first.id - second.id,
  )
  if (rows.length === 0) {
    return <p className="text-sm text-muted-foreground">Nenhuma operação pulada ou com falha.</p>
  }

  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Arquivo</TableHead>
          <TableHead>Estado</TableHead>
          <TableHead>Detalhe</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((row) => {
          const status = OPERATION_STATUS[row.status]
          return (
            <TableRow key={row.id}>
              <TableCell className="break-all whitespace-normal">
                {row.source}
                {ROLE_SUFFIX[row.role]}
              </TableCell>
              <TableCell>
                <Badge variant={status.variant}>{status.label}</Badge>
              </TableCell>
              <TableCell className="whitespace-normal">
                {row.reason ??
                  (row.status === 'done'
                    ? `Movida para ${row.destination}`
                    : 'Começou e não terminou: o desfazer confere o disco.')}
              </TableCell>
            </TableRow>
          )
        })}
      </TableBody>
    </Table>
  )
}
