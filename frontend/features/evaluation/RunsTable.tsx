import { useState } from 'react'
import { Link } from 'react-router'

import { InfoHint } from '@/shared/components/InfoHint'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'
import { Checkbox } from '@/shared/components/ui/checkbox'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/shared/components/ui/table'
import { formatNumber, formatProportion } from '@/shared/lib/format'

import { type RunInfo, useResumeRun } from './api'
import { formatDate } from './format'
import { RunStatusBadge } from './RunStatusBadge'

const MAX_COMPARED = 2
const RESUMABLE: RunInfo['status'][] = ['stopped', 'interrupted', 'failed']

type RunsTableProps = {
  runs: RunInfo[]
  // Com um trabalho rodando, nenhuma rodada pode ser retomada.
  busy: boolean
}

export function RunsTable({ runs, busy }: RunsTableProps) {
  const [compared, setCompared] = useState<number[]>([])
  const resume = useResumeRun()

  // A comparação mostra a rodada mais antiga à esquerda.
  const toggle = (runId: number, checked: boolean) =>
    setCompared((current) =>
      checked
        ? [...current, runId].slice(0, MAX_COMPARED).sort((a, b) => a - b)
        : current.filter((id) => id !== runId),
    )

  return (
    <Card>
      <CardHeader>
        <CardTitle>Rodadas</CardTitle>
        <CardDescription>
          Cada rodada guarda o modelo e o prompt que usou. Marque duas para vê-las lado a lado.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {resume.error && (
          <Alert variant="destructive">
            <AlertTitle>Não foi possível retomar a rodada</AlertTitle>
            <AlertDescription>{resume.error.message}</AlertDescription>
          </Alert>
        )}
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Comparar</TableHead>
              <TableHead>Data</TableHead>
              <TableHead>Modelo</TableHead>
              <TableHead>Amostra</TableHead>
              <TableHead>Status</TableHead>
              <TableHead>
                <span className="flex items-center gap-1.5">
                  Resultado
                  <InfoHint>
                    <p>
                      Das fotos que já têm tag e tiveram resposta válida do modelo, em quantas ele
                      disse exatamente as tags da foto. Exemplo: "120 de 160 (75%)". Quanto maior,
                      melhor; o relatório da rodada abre o resto.
                    </p>
                  </InfoHint>
                </span>
              </TableHead>
              <TableHead />
            </TableRow>
          </TableHeader>
          <TableBody>
            {runs.map((run) => (
              <TableRow key={run.id}>
                <TableCell>
                  <Checkbox
                    aria-label={`Comparar a rodada ${run.id}`}
                    checked={compared.includes(run.id)}
                    disabled={!compared.includes(run.id) && compared.length >= MAX_COMPARED}
                    onCheckedChange={(checked) => toggle(run.id, checked)}
                  />
                </TableCell>
                <TableCell>{formatDate(run.created_at)}</TableCell>
                <TableCell>{run.model}</TableCell>
                <TableCell>{formatNumber(run.total)} fotos</TableCell>
                <TableCell>
                  <div className="flex flex-col items-start gap-1">
                    <RunStatusBadge status={run.status} />
                    {run.processed < run.total && (
                      <span className="text-xs text-muted-foreground">
                        {formatNumber(run.processed)} de {formatNumber(run.total)}
                      </span>
                    )}
                  </div>
                </TableCell>
                <TableCell>
                  {run.counted === 0
                    ? 'sem resposta contada'
                    : `${formatProportion(run.correct, run.counted)} certas`}
                </TableCell>
                <TableCell>
                  <div className="flex justify-end gap-1">
                    {RESUMABLE.includes(run.status) && run.processed < run.total && (
                      <Button
                        variant="outline"
                        disabled={busy || resume.isPending}
                        onClick={() => resume.mutate(run.id)}
                      >
                        Retomar
                      </Button>
                    )}
                    <Button
                      variant="secondary"
                      nativeButton={false}
                      render={<Link to={`/classification/evaluation/runs/${run.id}`} />}
                    >
                      Abrir
                    </Button>
                  </div>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardContent>
      {compared.length === MAX_COMPARED && (
        <CardFooter>
          <Button
            nativeButton={false}
            render={
              <Link to={`/classification/evaluation/compare/${compared[0]}/${compared[1]}`} />
            }
          >
            Comparar as duas rodadas
          </Button>
        </CardFooter>
      )}
    </Card>
  )
}
