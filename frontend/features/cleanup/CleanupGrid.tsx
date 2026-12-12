import { type KeyboardEvent, type MouseEvent, useRef, useState } from 'react'

import { MediaThumbnail } from '@/shared/components/MediaThumbnail'
import { Button } from '@/shared/components/ui/button'
import { Kbd } from '@/shared/components/ui/kbd'
import { SelectionBar } from '@/shared/components/ui/selection-bar'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { formatCount, formatNumber } from '@/shared/lib/format'

import { type CleanupPhoto, type CleanupSummary, useCleanupDays, useSetDecision } from './api'
import { baseName, formatDay, formatTime } from './labels'
import { PhotoBadges } from './PhotoBadges'
import { ShortcutLegend } from './ShortcutLegend'
import { ZoomDialog } from './ZoomDialog'

type Decision = CleanupPhoto['decision']

type CleanupGridProps = {
  summary: CleanupSummary
  // O limite de nitidez de agora, que a lupa compara com o valor de cada foto.
  blurLimit: number
  // Outra tarefa em curso: descartar espera ela terminar.
  busy: boolean
  onDiscardMarked: () => void
}

// A direção de cada seta no teclado: o passo em colunas (x) e em linhas (y).
const ARROWS: Record<string, { x: number; y: number }> = {
  ArrowLeft: { x: -1, y: 0 },
  ArrowRight: { x: 1, y: 0 },
  ArrowUp: { x: 0, y: -1 },
  ArrowDown: { x: 0, y: 1 },
}

// A tecla de cada decisão: X descarta, P mantém, U volta a "sem decisão".
const DECISION_KEYS: Record<string, Decision> = { x: 'discard', p: 'keep', u: null }

// A grade da Limpeza: as fotos por dia, com o foco e a seleção no teclado e no mouse. Só uma foto
// está na ordem de tabulação (a que tem o foco); as setas movem o foco entre elas.
export function CleanupGrid({ summary, blurLimit, busy, onDiscardMarked }: CleanupGridProps) {
  const days = useCleanupDays()
  const setDecision = useSetDecision()
  const [selected, setSelected] = useState<ReadonlySet<number>>(new Set())
  const [anchorId, setAnchorId] = useState<number | null>(null)
  const [focusId, setFocusId] = useState<number | null>(null)
  const [zoomId, setZoomId] = useState<number | null>(null)
  const tiles = useRef(new Map<number, HTMLElement>())

  const loadedDays = days.data?.pages.flatMap((page) => page.days) ?? []
  const photos = loadedDays.flatMap((day) => day.photos)
  const total = days.data?.pages[0]?.total_days ?? 0
  const ids = photos.map((photo) => photo.item_id)
  // O foco que saiu da lista (a foto foi descartada) cai na primeira.
  const currentId = focusId !== null && ids.includes(focusId) ? focusId : (ids[0] ?? null)
  const zoomed = photos.find((photo) => photo.item_id === zoomId) ?? null

  const range = (from: number, to: number) => {
    const start = ids.indexOf(from)
    const end = ids.indexOf(to)
    return ids.slice(Math.min(start, end), Math.max(start, end) + 1)
  }

  // As fotos que X, P e U alcançam: a seleção ou, sem ela, a que tem o foco.
  const targets = () => {
    const chosen = ids.filter((id) => selected.has(id))
    return chosen.length > 0 ? chosen : currentId === null ? [] : [currentId]
  }

  const decide = (decision: Decision) => {
    const itemIds = targets()
    if (itemIds.length > 0) setDecision.mutate({ item_ids: itemIds, decision })
  }

  const moveTo = (id: number, options: { extend?: boolean; focus?: boolean } = {}) => {
    setFocusId(id)
    if (options.extend) {
      setSelected(new Set(range(anchorId ?? currentId ?? id, id)))
    } else {
      setSelected(new Set([id]))
      setAnchorId(id)
    }
    if (options.focus ?? true) tiles.current.get(id)?.focus()
  }

  // A foto vizinha na direção da seta: ao lado, na ordem; acima e abaixo, a da linha mais próxima
  // e da coluna mais perto, lidas da posição dos quadros na tela.
  const neighbor = (fromId: number, step: { x: number; y: number }) => {
    if (step.y === 0) return ids[ids.indexOf(fromId) + step.x] ?? null
    const origin = tiles.current.get(fromId)?.getBoundingClientRect()
    if (!origin) return null
    const column = origin.left + origin.width / 2
    let best: { id: number; rowGap: number; columnGap: number } | null = null
    for (const id of ids) {
      const rect = tiles.current.get(id)?.getBoundingClientRect()
      if (!rect) continue
      const rowGap = (rect.top - origin.top) * step.y
      if (rowGap < origin.height / 2) continue
      const columnGap = Math.abs(rect.left + rect.width / 2 - column)
      const closer =
        best === null ||
        rowGap < best.rowGap - 4 ||
        (Math.abs(rowGap - best.rowGap) <= 4 && columnGap < best.columnGap)
      if (closer) best = { id, rowGap, columnGap }
    }
    return best?.id ?? null
  }

  const handleKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.ctrlKey || event.metaKey || event.altKey || currentId === null) return
    const step = ARROWS[event.key]
    if (step) {
      event.preventDefault()
      const next = neighbor(currentId, step)
      if (next !== null) moveTo(next, { extend: event.shiftKey })
      return
    }
    if (event.key === ' ') {
      event.preventDefault()
      setZoomId(currentId)
      return
    }
    const decision = DECISION_KEYS[event.key.toLowerCase()]
    if (decision !== undefined) {
      event.preventDefault()
      decide(decision)
    }
  }

  const handleClick = (id: number, event: MouseEvent) => {
    setFocusId(id)
    if (event.shiftKey) {
      setSelected(new Set(range(anchorId ?? currentId ?? id, id)))
    } else if (event.ctrlKey || event.metaKey) {
      setSelected((current) => {
        const next = new Set(current)
        if (!next.delete(id)) next.add(id)
        return next
      })
      setAnchorId(id)
    } else {
      setSelected(new Set([id]))
      setAnchorId(id)
    }
  }

  const closeZoom = () => {
    const returnTo = currentId
    setZoomId(null)
    requestAnimationFrame(() => {
      if (returnTo !== null) tiles.current.get(returnTo)?.focus()
    })
  }

  const stepZoom = (step: number) => {
    if (zoomId === null) return
    const next = ids[ids.indexOf(zoomId) + step]
    if (next === undefined) return
    setZoomId(next)
    moveTo(next, { focus: false })
  }

  const decideZoomed = (decision: Decision) => {
    if (zoomId !== null) setDecision.mutate({ item_ids: [zoomId], decision })
  }

  return (
    <div className="flex flex-col gap-3">
      {/* Barra de ação */}
      <SelectionBar sticky className="flex flex-wrap items-center gap-2">
        <span className="tabular-nums">
          {formatCount(selected.size, 'foto selecionada', 'fotos selecionadas')}
        </span>
        <div className="flex flex-wrap gap-1.5">
          <Button
            variant="outline"
            size="sm"
            disabled={photos.length === 0}
            onClick={() => decide('discard')}
          >
            Descartar <Kbd>X</Kbd>
          </Button>
          <Button
            variant="outline"
            size="sm"
            disabled={photos.length === 0}
            onClick={() => decide('keep')}
          >
            Manter <Kbd>P</Kbd>
          </Button>
          <Button
            variant="outline"
            size="sm"
            disabled={photos.length === 0}
            onClick={() => decide(null)}
          >
            Sem decisão <Kbd>U</Kbd>
          </Button>
        </div>
        <Button
          size="sm"
          className="ml-auto"
          disabled={summary.marked === 0 || busy}
          onClick={onDiscardMarked}
        >
          Descartar marcadas ({formatNumber(summary.marked)})
        </Button>
      </SelectionBar>

      {/* Atalhos */}
      <ShortcutLegend />

      {/* Dias */}
      {days.isPending && <Skeleton className="h-40 w-full" />}
      {days.data && photos.length === 0 && (
        <p className="text-sm text-muted-foreground">
          Nenhuma foto na entrada para limpar. A Limpeza mostra as fotos que ainda não são cópia
          marcada na tela Duplicatas.
        </p>
      )}
      <div
        role="listbox"
        aria-label="Fotos da entrada por dia"
        aria-multiselectable
        className="flex flex-col gap-5"
        onKeyDown={handleKeyDown}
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
                  ref={(element) => {
                    if (element) tiles.current.set(photo.item_id, element)
                    else tiles.current.delete(photo.item_id)
                  }}
                  role="option"
                  aria-selected={selected.has(photo.item_id)}
                  tabIndex={photo.item_id === currentId ? 0 : -1}
                  className="w-full scroll-mt-40"
                  src={`/api/inventory/items/${photo.item_id}/thumbnail`}
                  video={photo.kind === 'video'}
                  duration={photo.duration_seconds}
                  caption={`${formatTime(photo.taken_at)} · ${baseName(photo.relative_path)}`}
                  captionTitle={photo.relative_path}
                  selected={selected.has(photo.item_id)}
                  tone={photo.marked ? 'discarded' : 'default'}
                  badge={<PhotoBadges photo={photo} />}
                  onClick={(event) => handleClick(photo.item_id, event)}
                  onDoubleClick={() => setZoomId(photo.item_id)}
                />
              ))}
            </div>
          </section>
        ))}
      </div>

      {/* Paginação */}
      {days.data && (
        <div className="flex flex-wrap items-center gap-3 text-sm text-muted-foreground">
          <span>
            Mostrando {formatCount(loadedDays.length, 'dia', 'dias')} de {formatNumber(total)}.
          </span>
          {days.hasNextPage && (
            <Button
              variant="outline"
              size="sm"
              disabled={days.isFetchingNextPage}
              onClick={() => days.fetchNextPage()}
            >
              Mostrar mais dias
            </Button>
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
