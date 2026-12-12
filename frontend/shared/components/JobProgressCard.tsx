import type { JobInfo } from '@/shared/api/jobs'
import { useStopJob } from '@/shared/api/jobs'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'
import { Progress } from '@/shared/components/ui/progress'
import { formatNumber } from '@/shared/lib/format'

// O que cada tipo de trabalho diz de si: o rótulo do título e as duas frases da descrição.
const JOB_COPY: Record<JobInfo['kind'], { title: string; running: string; stopping: string }> = {
  classification: {
    title: 'Classificando',
    running: 'O lote segue em segundo plano. Dá para sair desta tela.',
    stopping: 'Parando: o lote termina a foto em curso e pode ser retomado depois.',
  },
  evaluation: {
    title: 'Avaliando',
    running: 'A rodada segue em segundo plano. Dá para sair desta tela.',
    stopping: 'Parando: a rodada termina a foto em curso e pode ser retomada depois.',
  },
  inventory: {
    title: 'Inventariando',
    running: 'O inventário segue em segundo plano. Dá para sair desta tela.',
    stopping: 'Parando: o inventário termina o arquivo em curso e pode ser retomado depois.',
  },
  move_duplicates: {
    title: 'Movendo duplicatas',
    running: 'A mudança segue em segundo plano. Dá para sair desta tela.',
    stopping:
      'Parando: a mudança termina o arquivo em curso, e as marcadas que sobrarem seguem na prévia.',
  },
  apply: {
    title: 'Aplicando a revisão',
    running: 'A aplicação segue em segundo plano. Dá para sair desta tela.',
    stopping: 'Parando: a aplicação termina o arquivo em curso, e o que sobrar segue na prévia.',
  },
  undo: {
    title: 'Desfazendo',
    running: 'O desfazer segue em segundo plano. Dá para sair desta tela.',
    stopping: 'Parando: o desfazer termina o arquivo em curso e pode ser repetido depois.',
  },
  restore: {
    title: 'Restaurando da lixeira',
    running: 'A restauração segue em segundo plano. Dá para sair desta tela.',
    stopping: 'Parando: a restauração termina o arquivo em curso, e o que sobrar segue na lixeira.',
  },
  empty_trash: {
    title: 'Esvaziando a lixeira',
    running: 'O esvaziamento segue em segundo plano. Dá para sair desta tela.',
    stopping:
      'Parando: o esvaziamento termina o arquivo em curso, e o que sobrar segue na lixeira.',
  },
}

type JobProgressCardProps = {
  job: JobInfo
}

// O trabalho em curso: a fase (nos trabalhos que a têm), "37 de 200" e o botão que o para depois da unidade em andamento.
export function JobProgressCard({ job }: JobProgressCardProps) {
  const stop = useStopJob()
  const copy = JOB_COPY[job.kind]

  return (
    <Card>
      <CardHeader>
        <CardTitle>
          {copy.title}: {formatNumber(job.done)} de {formatNumber(job.total)}
        </CardTitle>
        <CardDescription>{stop.isSuccess ? copy.stopping : copy.running}</CardDescription>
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
        {job.phase && (
          <Badge variant="secondary" className="self-start">
            Fase: {job.phase}
          </Badge>
        )}
        <Progress value={(job.done / Math.max(job.total, 1)) * 100} />
        {job.stop_reason && <p className="text-sm text-muted-foreground">{job.stop_reason}</p>}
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
