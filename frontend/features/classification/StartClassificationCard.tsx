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
import { formatCount } from '@/shared/lib/format'
import { QUEUE_NOTE, QUEUED_NOTICE } from '@/shared/lib/jobCopy'

type StartClassificationCardProps = {
  // Os últimos limites usados, já lidos da configuração.
  limits: AppConfig['classification']
  digikamDatabase: AppConfig['digikam']['database']
  summary: ClassificationSummary
  // A tarefa em andamento, se houver: com ela, o lote entra na fila.
  job: JobInfo | null | undefined
}

export function StartClassificationCard({
  limits,
  digikamDatabase,
  summary,
  job,
}: StartClassificationCardProps) {
  const start = useStartClassification()
  const maxItems = useConfigField('classification.max_items', limits.max_items, numberCodec)
  const stopAt = useConfigField('classification.stop_at', limits.stop_at, optionalTextCodec)

  const blockedReason = !digikamDatabase
    ? 'Escolha o banco do digiKam na Configuração: dele vem a lista de tags.'
    : null

  const similarOffReason = limits.similar_photos
    ? null
    : 'Ligue as fotos parecidas na Configuração para classificar sem o modelo.'

  // Sem o modelo, o lote não tem limites: roda só o voto das fotos parecidas.
  function runWithoutModel() {
    start.mutate({ mode: 'level_zero', max_items: null, stop_at: null, retry_failures: false })
  }

  // Os limites que o lote do modelo leva são os dos campos, gravados antes de iniciar; o botão das
  // falhas as manda de volta à fila.
  async function runWithModel(mode: 'model' | 'level_two', retryFailures = false) {
    const saved = await Promise.all([maxItems.flush(), stopAt.flush()])
    if (saved.includes(false)) return
    start.mutate({
      mode,
      max_items: maxItems.draft,
      stop_at: stopAt.draft === '' ? null : stopAt.draft,
      retry_failures: retryFailures,
    })
  }

  // O nível 2 existe com um modelo maior na configuração.
  const hasHeavyModel = limits.heavy_model.trim() !== ''

  return (
    <Card>
      <CardHeader>
        <CardTitle>Classificar em lote</CardTitle>
        <CardDescription>
          "Classificar sem o modelo" dá a tag aos grupos em que as fotos parecidas da Biblioteca
          concordam, sem precisar do servidor do modelo. "Pedir ao modelo" aplica as fotos parecidas
          primeiro e roda o modelo de visão só nos grupos que ficaram sem resposta, um por vez,
          guardando cada resposta assim que ela chega. "Pedir ao modelo maior" refaz com o segundo
          modelo os grupos que o principal respondeu com confiança baixa ou "nenhuma destas" e que
          ninguém decidiu na Revisão. Parar e rodar de novo continua de onde parou. Os dois limites
          são opcionais, valem para o modelo e entre um grupo e outro: o grupo em curso termina.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form
          className="flex flex-col gap-4"
          onSubmit={(event) => {
            event.preventDefault()
            void runWithModel('model')
          }}
        >
          <div className="flex flex-wrap gap-4">
            <div className="w-48">
              <ConfigNumberField
                id="max-items"
                label="Máximo de mídias"
                description="Vazio: sem limite. O lote para entre um grupo e outro, então pode passar um pouco."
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
                type="button"
                variant="secondary"
                disabled={
                  blockedReason !== null ||
                  similarOffReason !== null ||
                  summary.waiting === 0 ||
                  start.isPending
                }
                onClick={runWithoutModel}
              >
                {start.isPending && <Spinner />}
                Classificar sem o modelo
              </Button>
              <Button
                type="submit"
                disabled={blockedReason !== null || summary.waiting === 0 || start.isPending}
              >
                {start.isPending && <Spinner />}
                Pedir ao modelo
              </Button>
              {hasHeavyModel && (
                <Button
                  type="button"
                  variant="outline"
                  disabled={
                    blockedReason !== null ||
                    summary.heavy_candidate_groups === 0 ||
                    start.isPending
                  }
                  onClick={() => void runWithModel('level_two')}
                >
                  {start.isPending && <Spinner />}
                  Pedir ao modelo maior (
                  {formatCount(summary.heavy_candidate_groups, 'grupo', 'grupos')})
                </Button>
              )}
              {summary.failed > 0 && (
                <Button
                  type="button"
                  variant="outline"
                  disabled={blockedReason !== null || start.isPending}
                  onClick={() => void runWithModel('model', true)}
                >
                  Tentar de novo as falhas
                </Button>
              )}
            </div>
            {blockedReason && <p className="text-sm text-muted-foreground">{blockedReason}</p>}
            {!blockedReason && similarOffReason && (
              <p className="text-sm text-muted-foreground">{similarOffReason}</p>
            )}
            {!blockedReason && job && <p className="text-sm text-muted-foreground">{QUEUE_NOTE}</p>}
            {start.data?.status === 'queued' && (
              <p className="text-sm text-muted-foreground">{QUEUED_NOTICE}</p>
            )}
            {!hasHeavyModel && (
              <p className="text-sm text-muted-foreground">
                O segundo modelo se escolhe na Configuração, em Avançado: com ele, o botão "Pedir ao
                modelo maior" responde os grupos que o principal não resolveu.
              </p>
            )}
            {!blockedReason && summary.waiting === 0 && (
              <p className="text-sm text-muted-foreground">Nenhuma mídia espera resposta.</p>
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
