import { useInventoryFailures } from '@/shared/api/inventory'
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
  // Com o inventário rodando, a lista é atualizada a cada segundo.
  running: boolean
}

// As mídias que ficaram registradas sem leitura completa, cada uma com o motivo.
export function FailuresTable({ running }: FailuresTableProps) {
  const { data: failures, error } = useInventoryFailures(running)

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
        <CardTitle>Não lidos por inteiro</CardTitle>
        <CardDescription>
          Ficam registrados com o motivo, e o inventário segue com o resto.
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
            {failures.map((item) => (
              <TableRow key={item.id}>
                <TableCell className="break-all whitespace-normal">{item.relative_path}</TableCell>
                <TableCell className="whitespace-normal">{item.failure_reason}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  )
}
