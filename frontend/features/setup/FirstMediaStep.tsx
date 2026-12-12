import type { AppConfig } from '@/shared/api/config'
import { useStartInventory } from '@/shared/api/inventory'
import { useCurrentJob } from '@/shared/api/jobs'
import { type SetupStatus, useInboxCounts } from '@/shared/api/setup'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import { Progress } from '@/shared/components/ui/progress'
import { Spinner } from '@/shared/components/ui/spinner'
import { formatMediaCounts, formatNumber, formatOtherFiles } from '@/shared/lib/format'

import { SetupStepFrame } from './SetupStepFrame'

type FirstMediaStepProps = {
  inbox: AppConfig['paths']['inbox']
  missingTools: SetupStatus['missing_tools']
}

// Passo 4: o que a Entrada já registrou e o botão que a roda. Concluir abre o Início com ou sem
// a Entrada rodada.
export function FirstMediaStep({ inbox, missingTools }: FirstMediaStepProps) {
  const { data: counts } = useInboxCounts()
  const { data: job } = useCurrentJob()
  const start = useStartInventory()
  const running = job?.kind === 'inventory'

  return (
    <SetupStepFrame
      step="first-media"
      title="As primeiras fotos"
      description="A Entrada percorre a pasta e registra cada arquivo, sem mexer neles. É o começo do fluxo."
    >
      {/* Programas que faltam */}
      {missingTools.map((tool) => (
        <Alert key={tool.id} variant="warning">
          <AlertTitle>{tool.title} não encontrado</AlertTitle>
          <AlertDescription>
            {tool.message} {tool.action}
          </AlertDescription>
        </Alert>
      ))}

      {/* Contagem da entrada */}
      <div className="flex flex-col gap-1">
        <p className="text-sm text-muted-foreground">Pasta de entrada: {inbox}</p>
        {counts === null && (
          <p className="text-sm text-muted-foreground">A pasta de entrada não existe.</p>
        )}
        {counts && (
          <>
            <p className="font-heading text-base font-medium">
              Na pasta: {formatNumber(counts.photos + counts.videos)}
            </p>
            <p className="text-sm text-muted-foreground">
              {formatMediaCounts(counts.photos, counts.videos)}
            </p>
            {counts.others > 0 && (
              <p className="text-sm text-muted-foreground">{formatOtherFiles(counts.others)}</p>
            )}
          </>
        )}
      </div>

      {/* Início da Entrada */}
      {running && (
        <div className="flex flex-col gap-2">
          <p className="text-sm">
            Inventariando: {formatNumber(job.done)} de {formatNumber(job.total)}
          </p>
          <Progress value={(job.done / Math.max(job.total, 1)) * 100} />
        </div>
      )}
      <div className="flex flex-col items-start gap-2">
        <Button disabled={job != null || start.isPending} onClick={() => start.mutate()}>
          {start.isPending && <Spinner />}
          Rodar a Entrada
        </Button>
        {job != null && !running && (
          <p className="text-sm text-muted-foreground">
            Já há um trabalho em andamento. Espere ele terminar.
          </p>
        )}
        <p className="text-sm text-muted-foreground">
          Dá para concluir agora: a Entrada segue em segundo plano e também roda depois, na tela
          Entrada.
        </p>
      </div>
      {start.error && (
        <Alert variant="destructive">
          <AlertTitle>Não foi possível iniciar a Entrada</AlertTitle>
          <AlertDescription>{start.error.message}</AlertDescription>
        </Alert>
      )}
    </SetupStepFrame>
  )
}
