import { useState } from 'react'

import { ShortcutList } from '@/shared/components/ShortcutList'
import { Button } from '@/shared/components/ui/button'
import { Kbd } from '@/shared/components/ui/kbd'
import { SelectionBar } from '@/shared/components/ui/selection-bar'
import { useGridSelection } from '@/shared/hooks/useGridSelection'
import { formatCount, formatNumber } from '@/shared/lib/format'

import type { TrashContents, TrashItem } from './api'
import { RestoreDialog } from './RestoreDialog'
import { TrashGroupSection } from './TrashGroupSection'
import { TrashZoomDialog } from './TrashZoomDialog'

const SHORTCUTS = [
  { keys: ['Clique'], action: 'selecionar' },
  { keys: ['Shift'], action: 'com clique ou setas, selecionar várias' },
  { keys: ['Ctrl'], action: 'com clique, juntar ou tirar uma' },
  { keys: ['Ctrl', 'A'], action: 'selecionar todas' },
  { keys: ['Espaço'], action: 'ampliar' },
]

type TrashGridProps = {
  groups: TrashContents['groups']
}

// As mídias da lixeira por execução, numa só grade de seleção: o clique, o Shift, o Ctrl e as
// setas valem entre execuções, na ordem da tela, e a restauração parte da seleção, de uma mídia
// ou de uma execução inteira.
export function TrashGrid({ groups }: TrashGridProps) {
  // As mídias que o diálogo de restauração mostra; vazio com o diálogo fechado.
  const [restoring, setRestoring] = useState<TrashItem['operation_id'][]>([])
  const [zoomId, setZoomId] = useState<TrashItem['operation_id'] | null>(null)

  const items = groups.flatMap((group) => group.items)
  const ids = items.map((item) => item.operation_id)
  const grid = useGridSelection({
    ids,
    onSelectAll: (select) => select(ids),
    onOpen: setZoomId,
  })
  // A seleção só guarda o que ainda está na lixeira.
  const selectedIds = ids.filter((id) => grid.selected.has(id))
  const zoomed = items.find((item) => item.operation_id === zoomId) ?? null

  const closeZoom = () => {
    const returnTo = grid.currentId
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

  const restoreZoomed = (operationId: TrashItem['operation_id']) => {
    setZoomId(null)
    setRestoring([operationId])
  }

  return (
    <div className="flex flex-col gap-3">
      {/* Faixa fixa: os atalhos ou, com seleção, as ações sobre ela */}
      <div className="sticky top-(--top-bar-height) z-30 flex h-13 items-center bg-background">
        {selectedIds.length > 0 ? (
          <SelectionBar placement="slot" className="flex flex-wrap items-center gap-2">
            <span className="tabular-nums">
              {formatCount(selectedIds.length, 'mídia selecionada', 'mídias selecionadas')}
            </span>
            <Button variant="outline" size="sm" onClick={() => setRestoring(selectedIds)}>
              Restaurar {formatNumber(selectedIds.length)}
            </Button>
            <Button variant="outline" size="sm" className="ml-auto" onClick={grid.clearSelection}>
              Limpar seleção <Kbd>Esc</Kbd>
            </Button>
          </SelectionBar>
        ) : (
          <ShortcutList shortcuts={SHORTCUTS} />
        )}
      </div>

      {/* Execuções */}
      <div
        {...grid.listProps}
        aria-label="Mídias da lixeira por execução"
        className="flex flex-col gap-5"
      >
        {groups.map((group) => (
          <TrashGroupSection
            key={group.run_id}
            group={group}
            tileProps={grid.tileProps}
            onOpen={setZoomId}
            onRestore={setRestoring}
          />
        ))}
      </div>

      {/* Ampliação */}
      <TrashZoomDialog
        item={zoomed}
        onStep={stepZoom}
        onRestore={restoreZoomed}
        onClose={closeZoom}
      />

      {/* Restauração */}
      <RestoreDialog
        operationIds={restoring}
        onClose={() => setRestoring([])}
        onRestored={grid.clearSelection}
      />
    </div>
  )
}
