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
import { Field, FieldDescription, FieldLabel } from '@/shared/components/ui/field'
import { Input } from '@/shared/components/ui/input'
import { Spinner } from '@/shared/components/ui/spinner'

import { useStartRun } from './api'

const DEFAULT_SAMPLE_SIZE = '200'
const MAX_SAMPLE_SIZE = 100_000

type StartRunCardProps = {
  // O trabalho em andamento, se houver: com ele, iniciar fica travado.
  job: JobInfo | null | undefined
}

export function StartRunCard({ job }: StartRunCardProps) {
  const [sampleSize, setSampleSize] = useState(DEFAULT_SAMPLE_SIZE)
  const start = useStartRun()

  const size = Number(sampleSize)
  const validSize = Number.isInteger(size) && size >= 1 && size <= MAX_SAMPLE_SIZE
  const blockedReason = job
    ? 'Já há um trabalho em andamento. Espere ele terminar ou pare-o.'
    : null

  return (
    <div className="flex flex-col gap-4">
      {/* Modelo e prompt que a rodada vai usar */}
      <ModelInUseCard />

      {/* Início da rodada */}
      <Card>
        <CardHeader>
          <CardTitle>Nova rodada</CardTitle>
          <CardDescription>
            O app sorteia fotos do acervo que já têm tag, algumas de cada tag para as raras não
            sumirem, pede ao modelo as tags de cada uma sem mostrar as verdadeiras e compara.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          <Field className="max-w-xs">
            <FieldLabel htmlFor="sample-size">Tamanho da amostra</FieldLabel>
            <Input
              id="sample-size"
              type="number"
              min={1}
              max={MAX_SAMPLE_SIZE}
              value={sampleSize}
              aria-invalid={validSize ? undefined : true}
              onChange={(event) => setSampleSize(event.target.value)}
            />
            <FieldDescription>Quantas fotos entram na rodada. Padrão: 200.</FieldDescription>
          </Field>
          <div className="flex flex-col items-start gap-2">
            <Button
              disabled={!validSize || blockedReason !== null || start.isPending}
              onClick={() => start.mutate(size)}
            >
              {start.isPending && <Spinner />}
              Iniciar avaliação
            </Button>
            {blockedReason && <p className="text-sm text-muted-foreground">{blockedReason}</p>}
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
