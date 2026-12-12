import { type ClassificationSummary, useStartClassification } from '@/shared/api/classification'
import type { AppConfig } from '@/shared/api/config'
import { numberCodec, optionalTextCodec, useConfigField } from '@/shared/api/configField'
import type { JobInfo } from '@/shared/api/jobs'
import { ConfigNumberField } from '@/shared/components/ConfigNumberField'
import { ConfigTextField } from '@/shared/components/ConfigTextField'
import { InfoHint } from '@/shared/components/InfoHint'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'
import { Spinner } from '@/shared/components/ui/spinner'
import { QUEUE_NOTE, QUEUED_NOTICE } from '@/shared/lib/jobCopy'

type StartClassificationCardProps = {
  // Os últimos limites usados, já lidos da configuração.
  limits: AppConfig['classification']
  digikamDatabase: AppConfig['digikam']['database']
  eventsBranch: AppConfig['events']['branch']
  summary: ClassificationSummary
  // A tarefa em andamento, se houver: com ela, o lote entra na fila.
  job: JobInfo | null | undefined
}

export function StartClassificationCard({
  limits,
  digikamDatabase,
  eventsBranch,
  summary,
  job,
}: StartClassificationCardProps) {
  const start = useStartClassification()
  const maxItems = useConfigField('classification.max_items', limits.max_items, numberCodec)
  const stopAt = useConfigField('classification.stop_at', limits.stop_at, optionalTextCodec)

  const blockedReason = !digikamDatabase
    ? 'Escolha o banco do digiKam na Configuração: dele vem a lista de tags.'
    : null

  // Sem foto na fila, o lote segue direto para os eventos quando o ramo deles está escolhido.
  const hasEventsStep = eventsBranch !== null && eventsBranch !== ''
  const nothingToRun = summary.waiting === 0 && !hasEventsStep

  // Os limites que o lote leva são os dos campos, gravados antes de iniciar; o segundo botão
  // manda as falhas de volta à fila.
  async function run(retryFailures: boolean) {
    const saved = await Promise.all([maxItems.flush(), stopAt.flush()])
    if (saved.includes(false)) return
    start.mutate({
      max_items: maxItems.draft,
      stop_at: stopAt.draft === '' ? null : stopAt.draft,
      retry_failures: retryFailures,
    })
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Classificar em lote</CardTitle>
        <CardDescription>
          Roda o modelo em cada foto que ainda não tem resposta, uma por vez, e guarda cada resposta
          assim que ela chega. Com todas as fotos respondidas e o ramo de eventos escolhido, o lote
          segue para os eventos. Parar e rodar de novo continua de onde parou. Os dois limites são
          opcionais e valem entre uma mídia e outra: a que está em curso termina.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form
          className="flex flex-col gap-4"
          onSubmit={(event) => {
            event.preventDefault()
            void run(false)
          }}
        >
          <div className="flex flex-wrap gap-4">
            <div className="w-48">
              <ConfigNumberField
                id="max-items"
                label="Máximo de mídias"
                description="Vazio: sem limite."
                min={1}
                field={maxItems}
              />
            </div>
            <div className="w-48">
              <ConfigTextField
                id="stop-at"
                label="Parar às"
                description="Vazio: sem horário."
                type="time"
                field={stopAt}
                hint={
                  <InfoHint>
                    <p>
                      O horário do relógio do computador em que o lote para. Vale para a próxima vez
                      que o relógio chegar nele, mesmo no dia seguinte.
                    </p>
                    <p>
                      Exemplo: iniciar às 23:00 com parada às 06:00 roda até as 06:00 da manhã
                      seguinte.
                    </p>
                  </InfoHint>
                }
              />
            </div>
          </div>

          <div className="flex flex-col items-start gap-2">
            <div className="flex flex-wrap gap-2">
              <Button
                type="submit"
                disabled={blockedReason !== null || nothingToRun || start.isPending}
              >
                {start.isPending && <Spinner />}
                Classificar as fotos sem resposta
              </Button>
              {summary.failed > 0 && (
                <Button
                  type="button"
                  variant="outline"
                  disabled={blockedReason !== null || start.isPending}
                  onClick={() => void run(true)}
                >
                  Tentar de novo as falhas
                </Button>
              )}
            </div>
            {blockedReason && <p className="text-sm text-muted-foreground">{blockedReason}</p>}
            {!blockedReason && job && <p className="text-sm text-muted-foreground">{QUEUE_NOTE}</p>}
            {start.data?.status === 'queued' && (
              <p className="text-sm text-muted-foreground">{QUEUED_NOTICE}</p>
            )}
            {!blockedReason && summary.waiting === 0 && (
              <p className="text-sm text-muted-foreground">
                {hasEventsStep
                  ? 'Nenhuma foto espera resposta: o lote vai direto aos eventos.'
                  : 'Nenhuma foto espera resposta.'}
              </p>
            )}
          </div>

          {start.error && (
            <Alert variant="destructive">
              <AlertTitle>Não foi possível iniciar o lote</AlertTitle>
              <AlertDescription>{start.error.message}</AlertDescription>
            </Alert>
          )}
        </form>
      </CardContent>
    </Card>
  )
}
