import type { JobInfo } from '@/api/jobs'
import { useStopJob } from '@/api/jobs'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Progress } from '@/components/ui/progress'

import { formatNumber } from './format'

type JobProgressCardProps = {
  job: JobInfo
}

// O trabalho em curso: "37 de 200" e o botão que o para depois da foto em andamento.
export function JobProgressCard({ job }: JobProgressCardProps) {
  const stop = useStopJob()

  return (
    <Card>
      <CardHeader>
        <CardTitle>
          Avaliando: {formatNumber(job.done)} de {formatNumber(job.total)}
        </CardTitle>
        <CardDescription>
          {stop.isSuccess
            ? 'Parando: a rodada termina a foto em curso e pode ser retomada depois.'
            : 'A rodada segue em segundo plano. Dá para sair desta tela.'}
        </CardDescription>
        <CardAction>
          <Button
            variant="destructive"
            disabled={stop.isPending || stop.isSuccess}
            onClick={() => stop.mutate()}
          >
            Parar
          </Button>
        </CardAction>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <Progress value={(job.done / Math.max(job.total, 1)) * 100} />
        {stop.error && (
          <Alert variant="destructive">
            <AlertTitle>Não foi possível parar</AlertTitle>
            <AlertDescription>{stop.error.message}</AlertDescription>
          </Alert>
        )}
      </CardContent>
    </Card>
  )
}
