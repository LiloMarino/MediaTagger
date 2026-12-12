import { Link } from 'react-router'

import type { AppConfig } from '@/shared/api/config'
import { useStartInventory } from '@/shared/api/inventory'
import type { JobInfo } from '@/shared/api/jobs'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'
import { Spinner } from '@/shared/components/ui/spinner'

type StartInventoryCardProps = {
  inbox: AppConfig['paths']['inbox']
  // O trabalho em andamento, se houver: com ele, iniciar fica travado.
  job: JobInfo | null | undefined
}

export function StartInventoryCard({ inbox, job }: StartInventoryCardProps) {
  const start = useStartInventory()

  const blockedReason = job
    ? 'Já há um trabalho em andamento. Espere ele terminar ou pare-o.'
    : !inbox
      ? 'Escolha a pasta de entrada na Configuração.'
      : null

  return (
    <Card>
      <CardHeader>
        <CardTitle>Inventário da entrada</CardTitle>
        <CardDescription>
          Percorre a pasta de entrada, sem mexer nos arquivos, e registra cada um com o tamanho, a
          data e, nas fotos, uma miniatura. Depois calcula os hashes da Biblioteca do digiKam e
          marca as duplicatas, exatas e perceptuais. O que já foi calculado e não mudou é pulado,
          então parar e rodar de novo continua de onde parou.
        </CardDescription>
        <CardAction>
          <Button variant="link" nativeButton={false} render={<Link to="/config" />}>
            Mudar na Configuração
          </Button>
        </CardAction>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <p className="text-sm">
          Pasta de entrada: <span className="font-medium">{inbox || 'nenhuma'}</span>
        </p>
        <div className="flex flex-col items-start gap-2">
          <Button
            disabled={blockedReason !== null || start.isPending}
            onClick={() => start.mutate()}
          >
            {start.isPending && <Spinner />}
            Inventariar a entrada
          </Button>
          {blockedReason && <p className="text-sm text-muted-foreground">{blockedReason}</p>}
        </div>
        {start.error && (
          <Alert variant="destructive">
            <AlertTitle>Não foi possível iniciar o inventário</AlertTitle>
            <AlertDescription>{start.error.message}</AlertDescription>
          </Alert>
        )}
      </CardContent>
    </Card>
  )
}
