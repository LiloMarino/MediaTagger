import { cn } from 'cn'
import { SearchIcon } from 'lucide-react'
import { useEffect, useState } from 'react'

import type { AppConfig } from '@/shared/api/config'
import { type ConfigFieldStatus, useConfigField } from '@/shared/api/configField'
import { ConfigFieldHeader } from '@/shared/components/ConfigFieldHeader'
import { InfoHint } from '@/shared/components/InfoHint'
import { Button } from '@/shared/components/ui/button'
import { Card, CardContent } from '@/shared/components/ui/card'
import { Slider } from '@/shared/components/ui/slider'
import { Spinner } from '@/shared/components/ui/spinner'
import { formatCount } from '@/shared/lib/format'

import type { DuplicateGroupsPage } from './api'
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
  // A primeira página dos grupos: traz a faixa, a hora e o total da última busca. Vazia enquanto
  // a lista carrega.
  lastSearch: DuplicateGroupsPage | undefined
  onSearch: () => void
  // Outra tarefa em curso trava o botão.
  searchDisabled: boolean
  // A busca pedida ou rodando.
  searching: boolean
}

const MINIMUM_LABEL = 'Semelhança mínima'
const MAXIMUM_LABEL = 'Semelhança máxima'
const LAST_INDEX = SCALE.length - 1

// As posições com número escrito sob a trilha: 75, 80, 88, 94, 98 e 100%.
const LABELED_INDEXES = [0, 3, 8, 12, 15, 17]
const LAST_LABELED_INDEX = LABELED_INDEXES.length - 1

const NOW_REFRESH_MS = 30_000
const MS_PER_MINUTE = 60_000
const MINUTES_PER_HOUR = 60
const MINUTES_PER_DAY = 1440

// O instante de agora, renovado de tempos em tempos para o "há 3 min" acompanhar o relógio.
function useNow() {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), NOW_REFRESH_MS)
    return () => clearInterval(timer)
  }, [])
  return now
}

// "há instantes", "há 3 min", "há 2 h", "há 4 d".
function formatAgo(from: string, now: number) {
  const minutes = Math.max(0, Math.floor((now - new Date(from).getTime()) / MS_PER_MINUTE))
  if (minutes < 1) return 'há instantes'
  if (minutes < MINUTES_PER_HOUR) return `há ${minutes} min`
  if (minutes < MINUTES_PER_DAY) return `há ${Math.floor(minutes / MINUTES_PER_HOUR)} h`
  return `há ${Math.floor(minutes / MINUTES_PER_DAY)} d`
}

// A faixa em texto: "94% a 100%".
function rangeText(minimum: number, maximum: number) {
  return `${percentAt(minimum)}% a ${percentAt(maximum)}%`
}

// Um estado só para o "Salvo" e o erro das duas chaves que o slider grava.
function mergedStatus(first: ConfigFieldStatus, second: ConfigFieldStatus): ConfigFieldStatus {
  for (const status of ['error', 'saving', 'saved'] as const) {
    if (first === status || second === status) return status
  }
  return 'idle'
}

// A faixa de semelhança da busca, num slider de duas alças que anda pelas posições da escala: o
// mínimo grava `phash_limit` e o máximo grava `max_similarity`, cada um ao soltar a alça. À direita,
// o estado da lista: a faixa e a hora da última busca, ou o botão que busca na faixa nova.
export function ToleranceCard({
  phashLimit,
  maxSimilarity,
  lastSearch,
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
  const now = useNow()

  // A faixa da última busca, nas posições da escala; vazia antes da primeira busca e na rodada
  // gravada sem faixa.
  const searchedRange: [number, number] | null =
    lastSearch?.searched_phash_limit != null && lastSearch.searched_max_similarity != null
      ? [
          indexOfBits(lastSearch.searched_phash_limit),
          indexOfPercent(lastSearch.searched_max_similarity),
        ]
      : null
  const changed =
    searchedRange === null || searchedRange[0] !== minimum || searchedRange[1] !== maximumIndex
  const status = mergedStatus(limit.status, maximum.status)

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
      <CardContent className="flex flex-wrap items-center gap-x-7 gap-y-3">
        {/* Slider */}
        <div className="flex w-105 max-w-full flex-col gap-1.5">
          <div className="flex items-center justify-between gap-2">
            <ConfigFieldHeader
              label="Semelhança"
              status={status}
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
            <span className="text-xl font-semibold tabular-nums">
              {rangeText(minimum, maximumIndex)}
            </span>
          </div>
          <Slider
            min={0}
            max={LAST_INDEX}
            step={1}
            value={[minimum, maximumIndex]}
            previousRange={searchedRange !== null && changed ? searchedRange : undefined}
            thumbCollisionBehavior="none"
            getAriaLabel={(index) => (index === 0 ? MINIMUM_LABEL : MAXIMUM_LABEL)}
            getAriaValueText={(value) => `${percentAt(value)}%`}
            onValueChange={(values) => setDragging(normalize(values))}
            onValueCommitted={commit}
          />
          {/* Escala */}
          <div aria-hidden className="relative h-4 text-xs text-muted-foreground tabular-nums">
            {LABELED_INDEXES.map((index, position) => (
              <span
                key={index}
                className={cn(
                  'absolute',
                  position > 0 && position < LAST_LABELED_INDEX && '-translate-x-1/2',
                  position === LAST_LABELED_INDEX && '-translate-x-full',
                  (index === minimum || index === maximumIndex) && 'font-semibold text-foreground',
                )}
                style={{ left: `${(index / LAST_INDEX) * 100}%` }}
              >
                {percentAt(index)}
              </span>
            ))}
          </div>
          {error && (
            <p className="text-xs text-destructive" role="alert">
              {error}
            </p>
          )}
        </div>

        {/* Estado da lista */}
        {(searching || lastSearch) && (
          <div className="flex min-w-0 flex-col items-start gap-1.5">
            {searching ? (
              <>
                <Button disabled>
                  <Spinner />
                  Buscando de {rangeText(minimum, maximumIndex)}…
                </Button>
                <p className="text-sm text-muted-foreground">
                  A lista abaixo troca quando a busca terminar.
                </p>
              </>
            ) : lastSearch && changed ? (
              <>
                <Button disabled={searchDisabled || status === 'saving'} onClick={onSearch}>
                  <SearchIcon data-icon="inline-start" />
                  Buscar de {rangeText(minimum, maximumIndex)}
                </Button>
                {searchedRange !== null && (
                  <p className="text-sm text-muted-foreground">
                    A lista abaixo é da busca de{' '}
                    <strong className="font-semibold text-foreground">
                      {rangeText(searchedRange[0], searchedRange[1])}
                    </strong>
                    .
                  </p>
                )}
              </>
            ) : (
              lastSearch && (
                <p className="max-w-[52ch] text-sm text-muted-foreground">
                  <strong className="font-semibold text-foreground">
                    De {rangeText(minimum, maximumIndex)}
                  </strong>
                  {lastSearch.searched_at && `, buscada ${formatAgo(lastSearch.searched_at, now)}`}:{' '}
                  {formatCount(lastSearch.total, 'grupo', 'grupos')}
                </p>
              )
            )}
          </div>
        )}
      </CardContent>
    </Card>
  )
}
