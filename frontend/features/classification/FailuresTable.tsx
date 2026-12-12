import { useClassificationFailures } from '@/shared/api/classification'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/shared/components/ui/table'

type FailuresTableProps = {
  // Com um lote rodando, a lista é atualizada a cada segundo.
  running: boolean
}

// As fotos cuja resposta não valeu, cada uma com o motivo.
export function FailuresTable({ running }: FailuresTableProps) {
  const { data: failures, error } = useClassificationFailures(running)

  if (error) {
    return (
      <Alert variant="destructive">
        <AlertTitle>Não foi possível listar as falhas</AlertTitle>
        <AlertDescription>{error.message}</AlertDescription>
      </Alert>
    )
  }
  if (!failures) return null

  return (
    <Card>
      <CardHeader>
        <CardTitle>Falhas</CardTitle>
        <CardDescription>
          Ficam registradas com o motivo e não voltam sozinhas à fila. "Tentar de novo as falhas" as
          manda de volta ao modelo.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Arquivo</TableHead>
              <TableHead>Motivo</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {failures.map((failure) => (
              <TableRow key={failure.item_id}>
                <TableCell className="break-all whitespace-normal">
                  {failure.relative_path}
                </TableCell>
                <TableCell className="whitespace-normal">{failure.reason}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  )
}
