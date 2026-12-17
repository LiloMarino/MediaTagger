import { ArrowLeftIcon, Undo2Icon } from 'lucide-react'
import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router'

import { Alert, AlertDescription } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import { Kbd } from '@/shared/components/ui/kbd'
import { Progress } from '@/shared/components/ui/progress'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { baseName } from '@/shared/lib/path'

import { type CleanupPhoto, type CleanupStateFilter, useSetDecision, zoomSrc } from './api'
import { TAB_LABELS } from './labels'
import { PhotoViewerDialog } from './PhotoViewerDialog'
import { ReviewDock } from './ReviewDock'
import { ReviewFinished } from './ReviewFinished'
import { ReviewStage } from './ReviewStage'

// Quantas prévias à frente já são carregadas, e a distância do fim da fila carregada em que a
// próxima página é pedida.
const PRELOAD_AHEAD = 3
const FETCH_AHEAD = 5

type Action = 'discard' | 'keep' | 'skip'

// O que foi feito numa foto: a posição dela na fila e a ação. A decisão anterior é a que a foto
// trazia ao abrir a fila.
type Step = { index: number; photo: CleanupPhoto; action: Action }

const ACTION_LABELS: Record<Action, string> = {
  discard: 'Descartada',
  keep: 'Mantida',
  skip: 'Pulada',
}

type PhotoReviewProps = {
  tab: CleanupStateFilter
  // A fila carregada até agora, fixada quando a revisão abriu, e quantas fotos a aba tinha então.
  photos: CleanupPhoto[]
  total: number
  hasMore: boolean
  loadingMore: boolean
  loadMoreFailed: boolean
  onLoadMore: () => void
  blurLimit: number
  minSide: number
  // As fotos que o descarte manda para a Lixeira, e outra tarefa em curso.
  marked: number
  busy: boolean
}

// A revisão uma a uma: a foto da vez grande e centrada, ← descarta, → mantém, Espaço pula, e a
// fila avança sozinha. A fila só cresce (as páginas seguintes chegam conforme se avança); a
// decisão de cada foto fica no servidor assim que o envio termina.
export function PhotoReview({
  tab,
  photos,
  total,
  hasMore,
  loadingMore,
  loadMoreFailed,
  onLoadMore,
  blurLimit,
  minSide,
  marked,
  busy,
}: PhotoReviewProps) {
  const navigate = useNavigate()
  const setDecision = useSetDecision()
  const [index, setIndex] = useState(0)
  const [steps, setSteps] = useState<Step[]>([])
  const [viewerOpen, setViewerOpen] = useState(false)
  const preloaded = useRef(new Map<number, HTMLImageElement>())

  const gridPath = tab === 'all' ? '/cleanup' : `/cleanup?state=${tab}`
  const current = photos[index] ?? null
  const finished = current === null && !hasMore
  const last = steps.at(-1) ?? null
  const sending = setDecision.isPending

  // A fila pede a página seguinte antes de a foto da vez ser a última carregada.
  useEffect(() => {
    if (hasMore && !loadingMore && !loadMoreFailed && photos.length - index <= FETCH_AHEAD) {
      onLoadMore()
    }
  }, [hasMore, loadingMore, loadMoreFailed, photos.length, index, onLoadMore])

  // As prévias das próximas fotos já estão no cache do navegador quando a troca chega.
  useEffect(() => {
    for (const photo of photos.slice(index + 1, index + 1 + PRELOAD_AHEAD)) {
      if (preloaded.current.has(photo.item_id)) continue
      const image = new Image()
      image.src = zoomSrc(photo)
      preloaded.current.set(photo.item_id, image)
    }
  }, [photos, index])

  const advance = (photo: CleanupPhoto, action: Action) => {
    setSteps((current) => [...current, { index, photo, action }])
    setIndex(index + 1)
  }

  const decide = (action: Action) => {
    if (current === null || sending) return
    if (action === 'skip') {
      setDecision.reset()
      advance(current, 'skip')
      return
    }
    setDecision.mutate(
      { item_ids: [current.item_id], decision: action },
      { onSuccess: () => advance(current, action) },
    )
  }

  // Desfazer volta à foto da última ação; a decisão enviada é desfeita reenviando a que ela
  // trazia.
  const undo = () => {
    if (last === null || sending) return
    const back = () => {
      setSteps((current) => current.slice(0, -1))
      setIndex(last.index)
    }
    if (last.action === 'skip') {
      setDecision.reset()
      back()
      return
    }
    setDecision.mutate(
      { item_ids: [last.photo.item_id], decision: last.photo.decision },
      { onSuccess: back },
    )
  }

  const handleKey = (event: KeyboardEvent) => {
    // A tecla segurada repete o keydown: só o primeiro decide ou pula.
    if (viewerOpen || event.altKey || event.repeat) return
    const key = event.key.toLowerCase()
    const command = event.ctrlKey || event.metaKey
    if (command && key === 'z') {
      event.preventDefault()
      undo()
      return
    }
    if (command || event.shiftKey) return
    const handled = (action: () => void) => {
      event.preventDefault()
      // O botão que ficou com o foco depois de um clique não repete a ação na tecla Espaço.
      if (document.activeElement instanceof HTMLElement) document.activeElement.blur()
      action()
    }
    if (key === 'escape') handled(() => void navigate(gridPath))
    else if (current === null) return
    else if (key === 'arrowleft') handled(() => decide('discard'))
    else if (key === 'arrowright') handled(() => decide('keep'))
    else if (key === ' ') handled(() => decide('skip'))
    else if (key === 'z') handled(() => setViewerOpen(true))
  }
  const onKeyDown = useEffectEvent(handleKey)

  // As teclas valem na página inteira; o diálogo de descarte e a prévia ampliada têm as deles.
  useEffect(() => {
    const listener = (event: KeyboardEvent) => {
      if (event.target instanceof Element && event.target.closest('[role="dialog"]')) return
      onKeyDown(event)
    }
    window.addEventListener('keydown', listener)
    return () => window.removeEventListener('keydown', listener)
  }, [])

  if (finished) {
    const count = (action: Action) => steps.filter((step) => step.action === action).length
    return (
      <div className="flex flex-col gap-4">
        <ReviewFinished
          tab={tab}
          total={photos.length}
          discarded={count('discard')}
          kept={count('keep')}
          skipped={count('skip')}
          marked={marked}
          busy={busy}
          gridPath={gridPath}
          onDiscarded={(sentQueueId) => void navigate(gridPath, { state: { sentQueueId } })}
          onSeeAuto={() => void navigate('/cleanup?state=auto')}
        />
        {last && (
          <div>
            <Button variant="ghost" size="sm" disabled={sending} onClick={undo}>
              <Undo2Icon aria-hidden />
              Desfazer a última <Kbd>Ctrl Z</Kbd>
            </Button>
          </div>
        )}
      </div>
    )
  }

  return (
    <div className="flex flex-col items-center gap-3">
      {/* Topo */}
      <div className="flex w-full flex-wrap items-center gap-x-4 gap-y-2">
        <Button variant="ghost" size="sm" nativeButton={false} render={<Link to={gridPath} />}>
          <ArrowLeftIcon aria-hidden />
          Voltar à grade <Kbd>Esc</Kbd>
        </Button>
        <div className="flex min-w-48 flex-1 items-center gap-3 text-sm text-muted-foreground">
          <span className="whitespace-nowrap">
            <b className="font-semibold text-foreground tabular-nums">
              {Math.min(index + 1, total)} de {total}
            </b>{' '}
            · {TAB_LABELS[tab]}
          </span>
          <Progress
            className="max-w-sm flex-1"
            value={(Math.min(index + 1, total) / total) * 100}
          />
        </div>
        {last && (
          <div className="flex items-center gap-2 rounded-full border bg-card py-0.5 pr-1 pl-3 text-sm">
            <span>
              Última: {ACTION_LABELS[last.action]} · {baseName(last.photo.relative_path)}
            </span>
            <Button variant="ghost" size="xs" disabled={sending} onClick={undo}>
              <Undo2Icon aria-hidden />
              Desfazer <Kbd>Ctrl Z</Kbd>
            </Button>
          </div>
        )}
      </div>

      {/* Foto */}
      {current ? (
        <ReviewStage
          key={current.item_id}
          photo={current}
          blurLimit={blurLimit}
          minSide={minSide}
          onOpen={() => setViewerOpen(true)}
        />
      ) : (
        <>
          <Skeleton className="h-[min(58vh,640px)] w-full" />
          {loadMoreFailed && (
            <Alert variant="destructive">
              <AlertDescription>
                Não foi possível carregar as próximas fotos.
                <Button variant="outline" size="sm" onClick={onLoadMore}>
                  Tentar de novo
                </Button>
              </AlertDescription>
            </Alert>
          )}
        </>
      )}

      {/* Ações */}
      <ReviewDock
        disabled={sending || current === null}
        onDiscard={() => decide('discard')}
        onSkip={() => decide('skip')}
        onKeep={() => decide('keep')}
      />
      {setDecision.error && (
        <p role="alert" className="text-sm text-destructive">
          Não foi possível gravar a decisão: {setDecision.error.message}
        </p>
      )}

      {/* Prévia ampliada */}
      <PhotoViewerDialog photo={viewerOpen ? current : null} onClose={() => setViewerOpen(false)} />
    </div>
  )
}
