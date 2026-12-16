import { type KeyboardEvent, type MouseEvent, useState } from 'react'
import { toast } from 'sonner'

import { EmptyCard } from '@/shared/components/EmptyCard'
import { MediaThumbnail } from '@/shared/components/MediaThumbnail'
import { Alert, AlertDescription } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import { Kbd } from '@/shared/components/ui/kbd'
import { SelectionBar } from '@/shared/components/ui/selection-bar'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { useEscapeKey } from '@/shared/hooks/useEscapeKey'
import { formatNumber } from '@/shared/lib/format'
import { UNDO_TOAST_MS } from '@/shared/lib/undoToast'

import { useKeepDuplicates, useKeptMedia, useRestoreDuplicates } from './api'

type KeptListProps = {
  // A aba está à vista: o Esc só limpa a seleção da aba que a pessoa vê.
  active: boolean
  // A tarefa em andamento ("a busca"), que trava o "Voltar a ser duplicata"; vazio sem tarefa.
  blockedBy: string | null
  // A execução rodando faz a lista ser lida a cada segundo.
  live: boolean
  // Leva à aba dos grupos, para a lista vazia.
  onShowGroups: () => void
}

// As mídias que a pessoa decidiu manter, em grade com seleção. "Voltar a ser duplicata" apaga a
// decisão das selecionadas, numa chamada só, e devolve cada uma ao grupo na hora.
export function KeptList({ active, blockedBy, live, onShowGroups }: KeptListProps) {
  const kept = useKeptMedia(true, live)
  const restore = useRestoreDuplicates()
  const keep = useKeepDuplicates()
  const [selectedIds, setSelectedIds] = useState<ReadonlySet<number>>(new Set())
  const [anchorId, setAnchorId] = useState<number | null>(null)

  const items = kept.data?.items ?? []
  // A seleção vale para o que a lista ainda mostra.
  const selected = items.filter((item) => selectedIds.has(item.item_id))
  const selectedCount = selected.length

  const clearSelection = () => {
    setSelectedIds(new Set())
    setAnchorId(null)
  }

  useEscapeKey(() => {
    if (active && selectedCount > 0) clearSelection()
  })

  if (kept.isPending) return <Skeleton className="h-32 w-full" />
  if (kept.error) {
    return (
      <Alert variant="destructive">
        <AlertDescription>{kept.error.message}</AlertDescription>
      </Alert>
    )
  }

  if (items.length === 0) {
    return (
      <EmptyCard
        title="Nenhuma cópia mantida"
        actions={
          <Button variant="outline" onClick={onShowGroups}>
            Ver as duplicatas
          </Button>
        }
      >
        Quando você escolher "Manter as duas" num grupo, a cópia vem para cá e segue o fluxo comum.
        Daqui ela volta a ser duplicata quando você quiser.
      </EmptyCard>
    )
  }

  // Clique alterna a foto; Shift+clique marca o intervalo desde a última clicada.
  const toggle = (itemId: number, withRange: boolean) => {
    const anchorIndex = items.findIndex((item) => item.item_id === anchorId)
    const index = items.findIndex((item) => item.item_id === itemId)
    const next = new Set(selectedIds)
    if (withRange && anchorIndex !== -1) {
      const [from, to] = anchorIndex < index ? [anchorIndex, index] : [index, anchorIndex]
      for (const item of items.slice(from, to + 1)) next.add(item.item_id)
    } else if (next.has(itemId)) {
      next.delete(itemId)
    } else {
      next.add(itemId)
    }
    setSelectedIds(next)
    setAnchorId(itemId)
  }

  const selectAll = () => setSelectedIds(new Set(items.map((item) => item.item_id)))

  const handleKeyDown = (event: KeyboardEvent, itemId: number) => {
    if (event.key !== 'Enter' && event.key !== ' ') return
    event.preventDefault()
    toggle(itemId, event.shiftKey)
  }

  const restoreSelected = () => {
    const itemIds = selected.map((item) => item.item_id)
    restore.mutate(
      { item_ids: itemIds },
      {
        onSuccess: () => {
          clearSelection()
          toast(
            `${itemIds.length === 1 ? '1 voltou' : `${formatNumber(itemIds.length)} voltaram`} a ser duplicata. Estão de novo nos grupos, fora da Limpeza até você decidir.`,
            {
              duration: UNDO_TOAST_MS,
              action: {
                label: 'Desfazer',
                onClick: () =>
                  keep
                    .mutateAsync({ item_ids: itemIds })
                    .catch((error: Error) => toast.error(error.message)),
              },
            },
          )
        },
      },
    )
  }

  return (
    <div className="flex flex-col gap-4">
      {/* Cabeçalho da lista */}
      <div className="flex flex-wrap items-center gap-3">
        <p className="min-w-0 flex-1 text-sm text-muted-foreground">
          Cópias que você disse não serem duplicata: seguem o fluxo comum. Voltar a ser duplicata as
          devolve ao grupo na hora.
        </p>
        <Button variant="outline" size="sm" onClick={selectAll}>
          Selecionar todas
        </Button>
      </div>

      {blockedBy && (
        <p className="text-sm text-muted-foreground">
          Voltar a ser duplicata espera {blockedBy} terminar.
        </p>
      )}

      {restore.error && (
        <Alert variant="destructive">
          <AlertDescription>{restore.error.message}</AlertDescription>
        </Alert>
      )}

      {/* Grade das mantidas */}
      <ul className="grid grid-cols-[repeat(auto-fill,minmax(11.25rem,1fr))] gap-4">
        {items.map((item) => {
          const isSelected = selectedIds.has(item.item_id)
          return (
            <li key={item.item_id} className="min-w-0">
              <MediaThumbnail
                className="w-full cursor-pointer"
                src={`/api/inventory/items/${item.item_id}/thumbnail`}
                video={item.media_kind === 'video'}
                caption={item.relative_path}
                captionTitle={item.path}
                selected={isSelected}
                role="button"
                tabIndex={0}
                aria-pressed={isSelected}
                aria-label={`Selecionar ${item.relative_path}`}
                onClick={(event: MouseEvent) => toggle(item.item_id, event.shiftKey)}
                onKeyDown={(event: KeyboardEvent) => handleKeyDown(event, item.item_id)}
              />
            </li>
          )
        })}
      </ul>

      {/* Barra de ação */}
      {selectedCount > 0 && (
        <SelectionBar placement="bottom" className="flex flex-wrap items-center gap-2">
          <span>
            {formatNumber(selectedCount)} de {formatNumber(items.length)} selecionadas
          </span>
          <Button variant="outline" size="sm" onClick={selectAll}>
            Selecionar todas
          </Button>
          <Button variant="outline" size="sm" onClick={clearSelection}>
            Desmarcar <Kbd>Esc</Kbd>
          </Button>
          <Button
            size="sm"
            className="ml-auto"
            disabled={restore.isPending || blockedBy !== null}
            onClick={restoreSelected}
          >
            Voltar {formatNumber(selectedCount)} a ser duplicata
          </Button>
        </SelectionBar>
      )}
    </div>
  )
}
