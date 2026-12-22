import { type HdFailure, useHdFailures } from '@/shared/api/hd'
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

type HdFailuresTableProps = {
  // Com o inventário do HD rodando, a lista é atualizada a cada segundo.
  running: boolean
}

function FailureRows({ failures, kind }: { failures: HdFailure[]; kind: string }) {
  return (
    <>
      {failures.map((item) => (
        <TableRow key={item.path}>
          <TableCell className="break-all whitespace-normal">{item.relative_path}</TableCell>
          <TableCell>{kind}</TableCell>
          <TableCell className="whitespace-normal">{item.reason}</TableCell>
        </TableRow>
      ))}
    </>
  )
}

// As pastas e os arquivos do HD que não abriram, cada um com o motivo.
export function HdFailuresTable({ running }: HdFailuresTableProps) {
  const { data: failures, error } = useHdFailures(running)

  if (error) {
    return (
      <Alert variant="destructive">
        <AlertTitle>Não foi possível listar o que não abriu no HD</AlertTitle>
        <AlertDescription>{error.message}</AlertDescription>
      </Alert>
    )
  }
  if (!failures || (failures.folders.length === 0 && failures.files.length === 0)) return null

  return (
    <Card>
      <CardHeader>
        <CardTitle>Não abriu no HD</CardTitle>
        <CardDescription>
          Fica registrado com o motivo, e o inventário do HD segue com o resto.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Caminho</TableHead>
              <TableHead>Tipo</TableHead>
              <TableHead>Motivo</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            <FailureRows failures={failures.folders} kind="Pasta" />
            <FailureRows failures={failures.files} kind="Arquivo" />
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  )
}
