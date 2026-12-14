import { useState } from 'react'

import type { AppConfig } from '@/shared/api/config'
import { type ConfigFieldStatus, useConfigField } from '@/shared/api/configField'
import { ConfigFieldHeader } from '@/shared/components/ConfigFieldHeader'
import { InfoHint } from '@/shared/components/InfoHint'
import { Button } from '@/shared/components/ui/button'
import { Card, CardContent } from '@/shared/components/ui/card'
import { Slider } from '@/shared/components/ui/slider'
import { Spinner } from '@/shared/components/ui/spinner'

import {
  bitsAt,
  indexOfBits,
  indexOfPercent,
  LAST_MINIMUM_INDEX,
  percentAt,
  SCALE,
} from './similarityScale'

type ToleranceCardProps = {
  phashLimit: AppConfig['duplicates']['phash_limit']
  maxSimilarity: AppConfig['duplicates']['max_similarity']
  onSearch: () => void
  // Uma busca já pedida ou outra tarefa em curso.
  searchDisabled: boolean
  searching: boolean
}

const MINIMUM_LABEL = 'Semelhança mínima'
const MAXIMUM_LABEL = 'Semelhança máxima'
const LAST_INDEX = SCALE.length - 1

// As posições com número escrito sob a trilha: 75, 80, 88, 94, 98 e 100%.
const LABELED_INDEXES = [0, 3, 8, 12, 15, 17]

// Um estado só para o "Salvo" e o erro das duas chaves que o slider grava.
function mergedStatus(first: ConfigFieldStatus, second: ConfigFieldStatus): ConfigFieldStatus {
  for (const status of ['error', 'saving', 'saved'] as const) {
    if (first === status || second === status) return status
  }
  return 'idle'
}

// A faixa de semelhança da busca, num slider de duas alças que anda pelas posições da escala: o
// mínimo grava `phash_limit` e o máximo grava `max_similarity`, cada um ao soltar a alça.
export function ToleranceCard({
  phashLimit,
  maxSimilarity,
  onSearch,
  searchDisabled,
  searching,
}: ToleranceCardProps) {
  const limit = useConfigField('duplicates.phash_limit', phashLimit)
  const maximum = useConfigField('duplicates.max_similarity', maxSimilarity)
  // A posição das alças durante o arrasto; fora dele, valem as chaves salvas.
  const [dragging, setDragging] = useState<[number, number] | null>(null)

  const savedMinimum = indexOfBits(limit.draft)
  const savedMaximum = indexOfPercent(maximum.draft)
  const [minimum, maximumIndex] = dragging ?? [savedMinimum, savedMaximum]
  const error = limit.error ?? maximum.error

  // A alça de mínimo não chega ao 100%: ele fica só para o máximo.
  const normalize = (values: readonly number[]): [number, number] => [
    Math.min(values[0] ?? 0, LAST_MINIMUM_INDEX),
    values[1] ?? LAST_INDEX,
  ]

  const commit = (values: readonly number[]) => {
    const [nextMinimum, nextMaximum] = normalize(values)
    if (nextMinimum !== savedMinimum) limit.change(bitsAt(nextMinimum))
    if (nextMaximum !== savedMaximum) maximum.change(percentAt(nextMaximum))
    setDragging(null)
  }

  return (
    <Card size="sm">
      <CardContent className="flex flex-wrap items-end gap-x-6 gap-y-3">
        <div className="flex w-full max-w-sm flex-col gap-1.5">
          <div className="flex items-center justify-between gap-2">
            <ConfigFieldHeader
              label="Semelhança"
              status={mergedStatus(limit.status, maximum.status)}
              hint={
                <InfoHint>
                  <p>
                    A semelhança compara a impressão digital das duas fotos reduzidas: 64 pontos de
                    claro e escuro. 100% = os 64 iguais; 94% = 60 de 64 iguais; 80% = 51 de 64.
                  </p>
                  <p>
                    Fotos sem relação empatam por acaso em uns 50%, por isso a faixa para em 75%.
                  </p>
                  <p>
                    Com o máximo em 99%, as idênticas saem da busca e ficam só as parecidas. Cada
                    par apontado ainda é conferido pedaço a pedaço nas miniaturas.
                  </p>
                </InfoHint>
              }
            />
            <span className="text-base font-semibold tabular-nums">
              {percentAt(minimum)}% a {percentAt(maximumIndex)}%
            </span>
          </div>
          <Slider
            min={0}
            max={LAST_INDEX}
            step={1}
            value={[minimum, maximumIndex]}
            thumbCollisionBehavior="none"
            getAriaLabel={(index) => (index === 0 ? MINIMUM_LABEL : MAXIMUM_LABEL)}
            getAriaValueText={(value) => `${percentAt(value)}%`}
            onValueChange={(values) => setDragging(normalize(values))}
            onValueCommitted={commit}
          />
          {/* Escala */}
          <div aria-hidden className="relative h-4 text-xs text-muted-foreground tabular-nums">
            {LABELED_INDEXES.map((index) => (
              <span
                key={index}
                className="absolute -translate-x-1/2"
                style={{ left: `${(index / LAST_INDEX) * 100}%` }}
              >
                {percentAt(index)}
              </span>
            ))}
          </div>
          <p
            className={error ? 'text-xs text-destructive' : 'text-xs text-muted-foreground'}
            role={error ? 'alert' : undefined}
          >
            {error ?? 'Vale na próxima busca.'}
          </p>
        </div>
        <Button variant="outline" disabled={searchDisabled} onClick={onSearch}>
          {searching && <Spinner />}
          Buscar de novo
        </Button>
      </CardContent>
    </Card>
  )
}
