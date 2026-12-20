import { ArrowRightIcon } from 'lucide-react'
import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { Link } from 'react-router'
import { toast } from 'sonner'

import { EmptyCard } from '@/shared/components/EmptyCard'
import { MediaThumbnail } from '@/shared/components/MediaThumbnail'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import { Kbd } from '@/shared/components/ui/kbd'
import { SelectionBar } from '@/shared/components/ui/selection-bar'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Spinner } from '@/shared/components/ui/spinner'
import { useGridSelection } from '@/shared/hooks/useGridSelection'
import { useSentinel } from '@/shared/hooks/useSentinel'
import { formatCount, formatDay, formatNumber } from '@/shared/lib/format'
import { baseName } from '@/shared/lib/path'
import { UNDO_TOAST_MS } from '@/shared/lib/undoToast'

import {
  type CleanupPhoto,
  type CleanupStateFilter,
  type CleanupSummary,
  stateAfter,
  useCleanupDays,
  useReadTab,
  useSetDecision,
} from './api'
import { formatTime, TAB_LABELS } from './labels'
import { PhotoBadges } from './PhotoBadges'
import { ShortcutLegend } from './ShortcutLegend'
import { ZoomDialog } from './ZoomDialog'

type Decision = CleanupPhoto['decision']

type CleanupGridProps = {
  // A aba aberta: a grade mostra só as fotos desse estado.
  state: CleanupStateFilter
  summary: CleanupSummary
  // Os limites de agora: a lupa compara a nitidez da foto com o primeiro, e o aviso da aba
  // vazia cita os dois.
  blurLimit: number
  minSide: number
}

// A tecla de cada decisão: X descarta, P mantém, U volta a "sem decisão".
const DECISION_KEYS: Record<string, Decision> = { x: 'discard', p: 'keep', u: null }

// O aviso de cada decisão, no singular e no plural.
const DECISION_TOASTS = {
  discard: ['foto descartada', 'fotos descartadas'],
  keep: ['foto mantida', 'fotos mantidas'],
  none: ['foto sem decisão', 'fotos sem decisão'],
} as const

// Um lote decidido de uma vez, com a decisão que cada foto tinha antes: o Ctrl+Z e o "Desfazer" do
// aviso devolvem cada foto a ela.
type DecisionBatch = { previous: ReadonlyMap<number, Decision> }

// O tom do quadro de cada estado: a decidida para sair escurece; a sugestão tem a moldura própria.
const TONES: Record<CleanupPhoto['state'], 'default' | 'auto' | 'discarded'> = {
  none: 'default',
  auto: 'auto',
  discarded: 'discarded',
  kept: 'default',
}

// A grade da Limpeza: as fotos de uma aba por dia, com o foco e a seleção no teclado e no mouse.
export function CleanupGrid({ state, summary, blurLimit, minSide }: CleanupGridProps) {
  const days = useCleanupDays(state)
  const setDecision = useSetDecision()
  const selectTab = useReadTab()
  const readTab = useReadTab()
  const [zoomId, setZoomId] = useState<number | null>(null)
  // Os lotes decididos nesta tela, do mais antigo ao mais novo; valem só enquanto a grade está
  // aberta e não vão para o diário.
  const batches = useRef<DecisionBatch[]>([])

  const loadedDays = days.data?.pages.flatMap((page) => page.days) ?? []
  const photos = loadedDays.flatMap((day) => day.photos)
  const total = days.data?.pages[0]?.total_days ?? 0
  const totalPhotos = days.data?.pages[0]?.total_photos ?? 0
  const ids = photos.map((photo) => photo.item_id)
  // A seleção vale também as fotos da aba que a rolagem ainda não carregou.
  const grid = useGridSelection({
    ids,
    onSelectAll: readWholeTab,
    onOpen: setZoomId,
    onKey: (event) => {
      const decision = DECISION_KEYS[event.key.toLowerCase()]
      if (decision !== undefined) {
        event.preventDefault()
        decide(decision)
      }
    },
  })
  const { selected, setSelected, clearSelection, currentId } = grid
  const zoomed = photos.find((photo) => photo.item_id === zoomId) ?? null
  const selectedCount = selected.size
  const loadMore = useSentinel(
    () => void days.fetchNextPage(),
    Boolean(days.hasNextPage) && !days.isFetchingNextPage && !days.isFetchNextPageError,
  )

  // As fotos que X, P e U alcançam: a seleção inteira ou, sem ela, a que tem o foco.
  const targets = () => {
    if (selected.size > 0) return [...selected]
    return currentId === null ? [] : [currentId]
  }

  // Lê a aba inteira, as fotos carregadas e as que a rolagem ainda não alcançou, e entrega os ids
  // a `select`.
  function readWholeTab(select: (ids: Iterable<number>) => void) {
    if (selectTab.isPending) return
    selectTab.mutate(state, {
      onSuccess: (tab) => select(tab.map((entry) => entry.item_id)),
      onError: (error) => toast.error(error.message),
    })
  }

  // Devolve cada foto do lote à decisão de antes, uma requisição por decisão distinta.
  const undoBatch = (batch: DecisionBatch) => {
    const index = batches.current.indexOf(batch)
    if (index === -1) return
    batches.current.splice(index, 1)
    const byDecision = new Map<Decision, number[]>()
    for (const [id, decision] of batch.previous) {
      byDecision.set(decision, [...(byDecision.get(decision) ?? []), id])
    }
    for (const [decision, itemIds] of byDecision) {
      setDecision.mutate({ item_ids: itemIds, decision })
    }
  }

  const undoLast = () => {
    const last = batches.current.at(-1)
    if (last) undoBatch(last)
  }

  // Depois de decidir, a seleção só guarda o que ainda está na aba: com fotos não carregadas ela
  // se desfaz; sem elas, saem as fotos que a decisão levou para outro estado.
  const settleSelection = (itemIds: number[], decision: Decision) => {
    if (itemIds.some((id) => !ids.includes(id))) {
      clearSelection()
      return
    }
    if (state === 'all') return
    const leaving = new Set(
      photos
        .filter((photo) => itemIds.includes(photo.item_id))
        .filter((photo) => stateAfter(decision, photo.reason) !== state)
        .map((photo) => photo.item_id),
    )
    setSelected((current) => new Set([...current].filter((id) => !leaving.has(id))))
  }

  // Grava a decisão e avisa com o "Desfazer" do lote; só entram no lote as fotos que mudam, com a
  // decisão que `before` guarda para cada uma.
  const applyDecision = (
    itemIds: number[],
    decision: Decision,
    before: ReadonlyMap<number, Decision>,
  ) => {
    const previous = new Map(
      itemIds
        .filter((id) => before.has(id) && before.get(id) !== decision)
        .map((id) => [id, before.get(id) ?? null] as const),
    )
    setDecision.mutate({ item_ids: itemIds, decision })
    settleSelection(itemIds, decision)
    if (previous.size === 0) return
    const batch: DecisionBatch = { previous }
    batches.current.push(batch)
    const [singular, plural] = DECISION_TOASTS[decision ?? 'none']
    toast(formatCount(previous.size, singular, plural), {
      duration: UNDO_TOAST_MS,
      action: { label: 'Desfazer', onClick: () => undoBatch(batch) },
    })
  }

  // Decide sobre as fotos. As decisões de antes vêm das fotos carregadas; com fotos não
  // carregadas, vêm da leitura da aba inteira feita neste momento.
  const decideOn = (itemIds: number[], decision: Decision) => {
    if (itemIds.length === 0) return
    if (itemIds.every((id) => ids.includes(id))) {
      applyDecision(
        itemIds,
        decision,
        new Map(photos.map((photo) => [photo.item_id, photo.decision] as const)),
      )
      return
    }
    readTab.mutate(state, {
      onSuccess: (tab) =>
        applyDecision(
          itemIds,
          decision,
          new Map(tab.map((entry) => [entry.item_id, entry.decision] as const)),
        ),
      onError: (error) => toast.error(error.message),
    })
  }

  const decide = (decision: Decision) => decideOn(targets(), decision)

  // Ctrl+Z (Cmd+Z) vale na página inteira, menos nos diálogos e nos campos de texto, que têm o
  // desfazer deles.
  const onUndoKey = useEffectEvent(undoLast)
  useEffect(() => {
    const listener = (event: globalThis.KeyboardEvent) => {
      if (!(event.ctrlKey || event.metaKey) || event.shiftKey || event.altKey) return
      if (event.key.toLowerCase() !== 'z' || event.repeat) return
      const target = event.target
      if (target instanceof Element && target.closest('[role="dialog"], input, textarea')) return
      event.preventDefault()
      onUndoKey()
    }
    window.addEventListener('keydown', listener)
    return () => window.removeEventListener('keydown', listener)
  }, [])

  const closeZoom = () => {
    const returnTo = currentId
    setZoomId(null)
    requestAnimationFrame(() => {
      if (returnTo !== null) grid.focusTile(returnTo)
    })
  }

  const stepZoom = (step: number) => {
    if (zoomId === null) return
    const next = ids[ids.indexOf(zoomId) + step]
    if (next === undefined) return
    setZoomId(next)
    grid.moveTo(next, { focus: false })
  }

  const decideZoomed = (decision: Decision) => {
    if (zoomId !== null) decideOn([zoomId], decision)
  }

  return (
    <div className="flex flex-col gap-3">
      {/* Faixa fixa: os atalhos ou, com seleção, as ações sobre ela */}
      <div className="sticky top-(--top-bar-height) z-30 flex h-13 items-center bg-background">
        {selectedCount > 0 ? (
          <SelectionBar placement="slot" className="flex flex-wrap items-center gap-2">
            <span className="tabular-nums">
              {formatCount(selectedCount, 'foto selecionada', 'fotos selecionadas')}
            </span>
            <div className="flex flex-wrap gap-1.5">
              <Button variant="outline" size="sm" onClick={() => decide('discard')}>
                Descartar <Kbd>X</Kbd>
              </Button>
              <Button variant="outline" size="sm" onClick={() => decide('keep')}>
                Manter <Kbd>P</Kbd>
              </Button>
              <Button variant="outline" size="sm" onClick={() => decide(null)}>
                Sem decisão <Kbd>U</Kbd>
              </Button>
            </div>
            <div className="ml-auto flex flex-wrap gap-1.5">
              {selectedCount < totalPhotos && (
                <Button
                  variant="outline"
                  size="sm"
                  disabled={selectTab.isPending}
                  onClick={() => readWholeTab(grid.selectIds)}
                >
                  {selectTab.isPending && <Spinner />}
                  Selecionar as {formatNumber(totalPhotos)} da aba <Kbd>Ctrl A</Kbd>
                </Button>
              )}
              <Button variant="outline" size="sm" onClick={clearSelection}>
                Limpar seleção <Kbd>Esc</Kbd>
              </Button>
            </div>
          </SelectionBar>
        ) : (
          <ShortcutLegend />
        )}
      </div>

      {/* Carregando e erro */}
      {days.isPending && (
        <div className="flex flex-col gap-3">
          <Skeleton className="h-5 w-72" />
          <div className="grid grid-cols-[repeat(auto-fill,minmax(8rem,1fr))] gap-3">
            {Array.from({ length: 12 }, (_, index) => (
              <Skeleton key={index} className="aspect-square" />
            ))}
          </div>
        </div>
      )}
      {days.isError && !days.data && (
        <Alert variant="destructive">
          <AlertTitle>As fotos não carregaram</AlertTitle>
          <AlertDescription>
            {days.error.message} As decisões que você já tomou estão salvas.
            <Button variant="outline" size="sm" onClick={() => void days.refetch()}>
              Tentar de novo
            </Button>
          </AlertDescription>
        </Alert>
      )}

      {/* Aba vazia */}
      {days.data && photos.length === 0 && (
        <EmptyTab state={state} summary={summary} blurLimit={blurLimit} minSide={minSide} />
      )}

      {/* Dias */}
      <div
        {...grid.listProps}
        aria-label="Fotos da entrada por dia"
        className="flex flex-col gap-5"
      >
        {loadedDays.map((day) => (
          <section
            key={day.day}
            role="group"
            aria-label={formatDay(day.day)}
            className="flex flex-col gap-2"
          >
            <h2 className="font-heading text-sm font-medium first-letter:uppercase">
              {formatDay(day.day)}{' '}
              <span className="font-normal text-muted-foreground">
                · {formatCount(day.photos.length, 'foto', 'fotos')}
              </span>
            </h2>
            <div className="grid grid-cols-[repeat(auto-fill,minmax(8rem,1fr))] gap-3">
              {day.photos.map((photo) => (
                <MediaThumbnail
                  key={photo.item_id}
                  {...grid.tileProps(photo.item_id)}
                  className="w-full scroll-mt-40"
                  src={`/api/inventory/items/${photo.item_id}/thumbnail`}
                  video={photo.kind === 'video'}
                  duration={photo.duration_seconds}
                  caption={`${formatTime(photo.taken_at)} · ${baseName(photo.relative_path)}`}
                  captionTitle={photo.relative_path}
                  tone={TONES[photo.state]}
                  badge={<PhotoBadges photo={photo} />}
                  onDoubleClick={() => setZoomId(photo.item_id)}
                />
              ))}
            </div>
          </section>
        ))}
      </div>

      {/* Fim da lista: o sentinela pede o próximo dia ao aparecer */}
      {days.data && (
        <div
          ref={loadMore}
          className="flex flex-col gap-2 text-center text-sm text-muted-foreground"
        >
          {days.isFetchingNextPage && <p>Carregando mais dias…</p>}
          {days.isFetchNextPageError && (
            <p>
              Não foi possível carregar mais dias.{' '}
              <Button variant="link" onClick={() => void days.fetchNextPage()}>
                Tentar de novo
              </Button>
            </p>
          )}
          {!days.hasNextPage && photos.length > 0 && (
            <p>{formatCount(total, 'dia', 'dias')} no total.</p>
          )}
        </div>
      )}

      {/* Lupa */}
      <ZoomDialog
        photo={zoomed}
        blurLimit={blurLimit}
        onStep={stepZoom}
        onDecide={decideZoomed}
        onClose={closeZoom}
      />
    </div>
  )
}

type EmptyTabProps = {
  state: CleanupStateFilter
  summary: CleanupSummary
  blurLimit: number
  minSide: number
}

// O que a aba diz quando não tem foto: a automática explica a regra e segue para a Classificação.
function EmptyTab({ state, summary, blurLimit, minSide }: EmptyTabProps) {
  if (state === 'auto') {
    return (
      <EmptyCard
        title="Nenhuma foto descartada automaticamente"
        actions={
          <Button nativeButton={false} render={<Link to="/classification" />}>
            Ir para a Classificação
            <ArrowRightIcon aria-hidden />
          </Button>
        }
      >
        Nenhum print, foto tremida (nitidez abaixo de {formatNumber(blurLimit)}) ou foto com o lado
        maior abaixo de {formatNumber(minSide)} px nas {formatNumber(summary.photos)} da entrada.
        Você pode seguir para a Classificação.
      </EmptyCard>
    )
  }
  if (state === 'all') {
    return (
      <p className="text-sm text-muted-foreground">
        Nenhuma foto na entrada para limpar. A Limpeza mostra as fotos que ainda não são cópia
        marcada na tela Duplicatas.
      </p>
    )
  }
  return <p className="text-sm text-muted-foreground">Nenhuma foto em “{TAB_LABELS[state]}”.</p>
}
