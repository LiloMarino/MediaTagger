import { useState } from 'react'

import type { JobInfo } from '@/shared/api/jobs'
import { ModelInUseCard } from '@/shared/components/ModelInUseCard'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'
import { Checkbox } from '@/shared/components/ui/checkbox'
import { Field, FieldDescription, FieldLabel } from '@/shared/components/ui/field'
import { Input } from '@/shared/components/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/shared/components/ui/select'
import { Spinner } from '@/shared/components/ui/spinner'
import { QUEUE_NOTE } from '@/shared/lib/jobCopy'

import { type StartRunRequest, useStartRun } from './api'

const DEFAULT_SAMPLE_SIZE = '200'
const MAX_SAMPLE_SIZE = 100_000

const MOSAIC_OPTIONS: { value: StartRunRequest['mosaic_size']; label: string }[] = [
  { value: 1, label: '1 mídia por chamada' },
  { value: 4, label: '4 mídias por chamada' },
  { value: 9, label: '9 mídias por chamada' },
]

type StartRunCardProps = {
  // A tarefa em andamento, se houver: com ela, a rodada entra na fila.
  job: JobInfo | null | undefined
}

export function StartRunCard({ job }: StartRunCardProps) {
  const [sampleSize, setSampleSize] = useState(DEFAULT_SAMPLE_SIZE)
  const [mosaicSize, setMosaicSize] = useState<StartRunRequest['mosaic_size']>(9)
  const [useCalendar, setUseCalendar] = useState(true)
  const [simulateApprovals, setSimulateApprovals] = useState(false)
  const start = useStartRun()

  const size = Number(sampleSize)
  const validSize = Number.isInteger(size) && size >= 1 && size <= MAX_SAMPLE_SIZE

  return (
    <div className="flex flex-col gap-4">
      {/* Modelo que a rodada vai usar */}
      <ModelInUseCard />

      {/* Início da rodada */}
      <Card>
        <CardHeader>
          <CardTitle>Nova rodada</CardTitle>
          <CardDescription>
            O app sorteia grupos de mídias do acervo que já têm tag, de tags variadas para as raras
            não sumirem, pede ao modelo a tag de cada grupo sem mostrar as verdadeiras e compara com
            as que o acervo tem. Mude o mosaico e o calendário entre as rodadas para ver o que cada
            um muda no acerto.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          <Field className="max-w-xs">
            <FieldLabel htmlFor="sample-size">Tamanho da amostra (grupos)</FieldLabel>
            <Input
              id="sample-size"
              type="number"
              min={1}
              max={MAX_SAMPLE_SIZE}
              value={sampleSize}
              aria-invalid={validSize ? undefined : true}
              onChange={(event) => setSampleSize(event.target.value)}
            />
            <FieldDescription>
              Quantos grupos de mídias entram na rodada. Padrão: 200.
            </FieldDescription>
          </Field>
          <Field className="max-w-xs">
            <FieldLabel htmlFor="mosaic-size">Tamanho do mosaico</FieldLabel>
            <Select
              items={MOSAIC_OPTIONS}
              value={mosaicSize}
              onValueChange={(chosen) => chosen !== null && setMosaicSize(chosen)}
            >
              <SelectTrigger id="mosaic-size" className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {MOSAIC_OPTIONS.map((option) => (
                  <SelectItem key={option.value} value={option.value}>
                    {option.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <FieldDescription>
              Com 4, cada mídia aparece maior e com mais detalhe, mas o grupo gasta mais chamadas.
            </FieldDescription>
          </Field>
          <Field orientation="horizontal" className="max-w-md">
            <Checkbox
              id="use-calendar"
              checked={useCalendar}
              onCheckedChange={(checked) => setUseCalendar(checked)}
            />
            <div className="flex flex-col gap-1">
              <FieldLabel htmlFor="use-calendar">Usar o calendário</FieldLabel>
              <FieldDescription>
                Manda ao modelo as tags de evento perto do dia do grupo em outros anos.
              </FieldDescription>
            </div>
          </Field>
          <Field orientation="horizontal" className="max-w-md">
            <Checkbox
              id="simulate-approvals"
              checked={simulateApprovals}
              onCheckedChange={(checked) => setSimulateApprovals(checked)}
            />
            <div className="flex flex-col gap-1">
              <FieldLabel htmlFor="simulate-approvals">Simular aprovações</FieldLabel>
              <FieldDescription>
                A primeira metade dos grupos, em ordem de tempo, entra como aprovada, com as tags
                verdadeiras, e a outra metade é medida duas vezes: sem nenhuma foto da amostra no
                índice de fotos parecidas e no calendário, e com só a metade aprovada. A diferença é
                o ganho de ter revisado a primeira metade. Custa perto de uma rodada normal. Uma
                foto aprovada a até 2 dias do grupo medido continua fora do voto dele.
              </FieldDescription>
            </div>
          </Field>
          <div className="flex flex-col items-start gap-2">
            <Button
              disabled={!validSize || start.isPending}
              onClick={() =>
                start.mutate({
                  sample_size: size,
                  mosaic_size: mosaicSize,
                  use_calendar: useCalendar,
                  simulate_approvals: simulateApprovals,
                })
              }
            >
              {start.isPending && <Spinner />}
              Iniciar avaliação
            </Button>
            {job && <p className="text-sm text-muted-foreground">{QUEUE_NOTE}</p>}
          </div>
          {start.error && (
            <Alert variant="destructive">
              <AlertTitle>Não foi possível iniciar a rodada</AlertTitle>
              <AlertDescription>{start.error.message}</AlertDescription>
            </Alert>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
