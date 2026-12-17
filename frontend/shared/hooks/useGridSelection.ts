import { type KeyboardEvent, type MouseEvent, useEffect, useRef, useState } from 'react'

import { useEscapeKey } from '@/shared/hooks/useEscapeKey'

// A direção de cada seta no teclado: o passo em colunas (x) e em linhas (y).
const ARROWS: Record<string, { x: number; y: number }> = {
  ArrowLeft: { x: -1, y: 0 },
  ArrowRight: { x: 1, y: 0 },
  ArrowUp: { x: 0, y: -1 },
  ArrowDown: { x: 0, y: 1 },
}

type GridSelectionOptions = {
  // Os ids dos quadros na ordem da tela: o intervalo do Shift e as setas seguem essa ordem.
  ids: readonly number[]
  // Ctrl+A: quem usa decide quais ids entram e os entrega a `select`.
  onSelectAll: (select: (ids: Iterable<number>) => void) => void
  // Espaço sobre o quadro com o foco.
  onOpen: (id: number) => void
  // As teclas que a grade não conhece, sem Ctrl, Cmd nem Alt, com o quadro que tem o foco.
  onKey?: (event: KeyboardEvent<HTMLElement>, currentId: number) => void
}

// A seleção de uma grade de quadros: o foco do teclado, o clique, o Ctrl, o Shift e as setas pela
// geometria. Só um quadro está na ordem de tabulação (o que tem o foco); as setas movem o foco
// entre eles. O Esc limpa a seleção.
export function useGridSelection({ ids, onSelectAll, onOpen, onKey }: GridSelectionOptions) {
  const [selected, setSelected] = useState<ReadonlySet<number>>(new Set())
  const [anchorId, setAnchorId] = useState<number | null>(null)
  const [focus, setFocus] = useState<{ id: number; index: number } | null>(null)
  const tiles = useRef(new Map<number, HTMLElement>())

  // O quadro que sai da grade passa o foco para o que ocupa o lugar dele.
  const currentId =
    focus !== null && ids.includes(focus.id)
      ? focus.id
      : (ids[Math.min(focus?.index ?? 0, ids.length - 1)] ?? null)

  // O foco do teclado acompanha o quadro que o recebeu depois que o anterior saiu da lista.
  useEffect(() => {
    if (focus !== null && currentId !== null && document.activeElement === document.body) {
      tiles.current.get(currentId)?.focus()
    }
  }, [focus, currentId])

  const range = (from: number, to: number) => {
    const start = ids.indexOf(from)
    const end = ids.indexOf(to)
    return ids.slice(Math.min(start, end), Math.max(start, end) + 1)
  }

  const clearSelection = () => {
    setSelected(new Set())
    setAnchorId(null)
  }
  useEscapeKey(clearSelection)

  // Seleciona exatamente `selectedIds`, com o quadro do foco como âncora do próximo intervalo.
  const selectIds = (selectedIds: Iterable<number>) => {
    setSelected(new Set(selectedIds))
    setAnchorId(currentId)
  }

  const focusOn = (id: number) => setFocus({ id, index: ids.indexOf(id) })

  const focusTile = (id: number) => tiles.current.get(id)?.focus()

  const moveTo = (id: number, options: { extend?: boolean; focus?: boolean } = {}) => {
    focusOn(id)
    if (options.extend) {
      setSelected(new Set(range(anchorId ?? currentId ?? id, id)))
    } else {
      setSelected(new Set([id]))
      setAnchorId(id)
    }
    if (options.focus ?? true) focusTile(id)
  }

  // O quadro vizinho na direção da seta: ao lado, na ordem; acima e abaixo, o da linha mais
  // próxima e da coluna mais perto, lidos da posição dos quadros na tela.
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

  // Só as teclas que vêm de um quadro valem: os botões entre os quadros ficam com as deles.
  const handleKeyDown = (event: KeyboardEvent<HTMLElement>) => {
    if (currentId === null) return
    if (!(event.target instanceof Element) || !event.target.closest('[role="option"]')) return
    if ((event.ctrlKey || event.metaKey) && !event.altKey && event.key.toLowerCase() === 'a') {
      event.preventDefault()
      if (!event.repeat) onSelectAll(selectIds)
      return
    }
    if (event.ctrlKey || event.metaKey || event.altKey) return
    const step = ARROWS[event.key]
    if (step) {
      event.preventDefault()
      const next = neighbor(currentId, step)
      if (next !== null) moveTo(next, { extend: event.shiftKey })
      return
    }
    if (event.key === ' ') {
      event.preventDefault()
      onOpen(currentId)
      return
    }
    onKey?.(event, currentId)
  }

  const handleClick = (id: number, event: MouseEvent) => {
    focusOn(id)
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

  // As props do `listbox` que reúne todos os quadros; o `aria-label` é de quem usa.
  const listProps = {
    role: 'listbox',
    'aria-multiselectable': true,
    onKeyDown: handleKeyDown,
  } as const

  // As props de cada quadro: a referência para as setas lerem a posição, o papel de opção, a
  // seleção e o clique.
  const tileProps = (id: number) => ({
    ref: (element: HTMLElement | null) => {
      if (element) tiles.current.set(id, element)
      else tiles.current.delete(id)
    },
    role: 'option',
    'aria-selected': selected.has(id),
    tabIndex: id === currentId ? 0 : -1,
    selected: selected.has(id),
    onClick: (event: MouseEvent) => handleClick(id, event),
  })

  return {
    selected,
    setSelected,
    selectIds,
    clearSelection,
    currentId,
    focusTile,
    moveTo,
    listProps,
    tileProps,
  }
}

export type GridSelection = ReturnType<typeof useGridSelection>
