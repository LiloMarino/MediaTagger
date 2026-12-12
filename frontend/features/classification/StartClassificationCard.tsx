import { useForm } from 'react-hook-form'
import { Link } from 'react-router'

import { type ClassificationSummary, useStartClassification } from '@/shared/api/classification'
import type { AppConfig } from '@/shared/api/config'
import type { JobInfo } from '@/shared/api/jobs'
import { InfoHint } from '@/shared/components/InfoHint'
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
import { Field, FieldDescription, FieldError, FieldLabel } from '@/shared/components/ui/field'
import { Input } from '@/shared/components/ui/input'
import { Spinner } from '@/shared/components/ui/spinner'

type StartClassificationCardProps = {
  // Os últimos limites usados, já lidos da configuração.
  limits: AppConfig['classification']
  digikamDatabase: AppConfig['digikam']['database']
  eventsBranch: AppConfig['events']['branch']
  modelName: AppConfig['model']['name']
  summary: ClassificationSummary
  // O trabalho em andamento, se houver: com ele, iniciar fica travado.
  job: JobInfo | null | undefined
}

export function StartClassificationCard({
  limits,
  digikamDatabase,
  eventsBranch,
  modelName,
  summary,
  job,
}: StartClassificationCardProps) {
  const start = useStartClassification()
  const { register, handleSubmit, formState } = useForm<AppConfig['classification']>({
    values: limits,
  })
  const { errors } = formState

  const blockedReason = job
    ? 'Já há um trabalho em andamento. Espere ele terminar ou pare-o.'
    : !digikamDatabase
      ? 'Escolha o banco do digiKam na Configuração: dele vem a lista de tags.'
      : !modelName
        ? 'Escolha o modelo na Configuração.'
        : null

  // Sem foto na fila, o lote segue direto para os eventos quando o ramo deles está escolhido.
  const hasEventsStep = eventsBranch !== null && eventsBranch !== ''
  const nothingToRun = summary.waiting === 0 && !hasEventsStep

  // Os dois botões levam os mesmos limites; o segundo manda as falhas de volta à fila.
  const run = (retryFailures: boolean) =>
    handleSubmit((values) => start.mutate({ ...values, retry_failures: retryFailures }))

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
        <CardAction>
          <Button variant="link" nativeButton={false} render={<Link to="/config" />}>
            Mudar na Configuração
          </Button>
        </CardAction>
      </CardHeader>
      <CardContent>
        <form className="flex flex-col gap-4" onSubmit={run(false)}>
          <div className="flex flex-wrap gap-4">
            <Field className="w-48" data-invalid={errors.max_items ? true : undefined}>
              <FieldLabel htmlFor="max-items">Máximo de mídias</FieldLabel>
              <Input
                id="max-items"
                type="number"
                min={1}
                aria-invalid={errors.max_items ? true : undefined}
                {...register('max_items', {
                  setValueAs: (value: string) => (value === '' ? null : Number(value)),
                  validate: (value) =>
                    value === null ||
                    (Number.isInteger(value) && value >= 1) ||
                    'Informe um número inteiro, de 1 em diante.',
                })}
              />
              {errors.max_items ? (
                <FieldError>{errors.max_items.message}</FieldError>
              ) : (
                <FieldDescription>Vazio: sem limite.</FieldDescription>
              )}
            </Field>

            <Field className="w-48">
              <div className="flex items-center gap-1.5">
                <FieldLabel htmlFor="stop-at">Parar às</FieldLabel>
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
              </div>
              <Input
                id="stop-at"
                type="time"
                {...register('stop_at', {
                  setValueAs: (value: string) => (value === '' ? null : value),
                })}
              />
              <FieldDescription>Vazio: sem horário.</FieldDescription>
            </Field>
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
                  onClick={run(true)}
                >
                  Tentar de novo as falhas
                </Button>
              )}
            </div>
            {blockedReason && <p className="text-sm text-muted-foreground">{blockedReason}</p>}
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
