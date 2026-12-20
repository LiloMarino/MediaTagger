import { useEffect, useEffectEvent, useState } from 'react'

import type { ReviewDecision, ReviewGroup, ReviewSituation } from '@/shared/api/review'
import { Alert, AlertDescription } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import { Kbd } from '@/shared/components/ui/kbd'
import { SelectionBar } from '@/shared/components/ui/selection-bar'
import { useGridSelection } from '@/shared/hooks/useGridSelection'
import { useSentinel } from '@/shared/hooks/useSentinel'
import { formatCount } from '@/shared/lib/format'

import {
  ALTERNATIVE_KEYS,
  asksComplement,
  groupSections,
  hasOpenMedia,
  needsName,
  type ReviewView,
  SITUATION_EMPTY,
} from './labels'
import { NewTagNameDialog } from './NewTagNameDialog'
import { ReviewGroupCell } from './ReviewGroupCell'
import { ReviewGroupDialog } from './ReviewGroupDialog'
import { ReviewShortcutLegend } from './ReviewShortcutLegend'
import { type DecisionExtra, useGroupDecisions } from './useGroupDecisions'

// Quantos grupos a grade mostra de uma vez; o sentinela do fim pede os seguintes.
const GROUPS_PER_PAGE = 48

type ReviewGridProps = {
  groups: ReviewGroup[]
  situation: ReviewSituation
  view: ReviewView
}

// A grade da Revisão: um quadro por grupo, em seções por dia ou por tag, com o foco e a seleção no
// teclado e no mouse. Cada decisão vale por grupo; com vários selecionados, aceitar e ficar sem tag
// valem para todos que não pedem nome nem complemento.
export function ReviewGrid({ groups, situation, view }: ReviewGridProps) {
  const decisions = useGroupDecisions()
  const [limit, setLimit] = useState(GROUPS_PER_PAGE)
  const [openKey, setOpenKey] = useState<string | null>(null)
  // O grupo de tag nova que espera o nome da filha para ser aceito.
  const [naming, setNaming] = useState<ReviewGroup | null>(null)
  // Quantos grupos o último lote deixou de fora por pedirem nome ou complemento.
  const [leftOut, setLeftOut] = useState(0)

  const sections = groupSections(groups, view)
  const ordered = sections.flatMap((section) => section.groups)
  const visibleIds = new Set(ordered.slice(0, limit).map((group) => group.id))
  const shownSections = sections
    .map((section) => ({
      ...section,
      groups: section.groups.filter((group) => visibleIds.has(group.id)),
    }))
    .filter((section) => section.groups.length > 0)
  const shown = shownSections.flatMap((section) => section.groups)
  const loadMore = useSentinel(() => setLimit(limit + GROUPS_PER_PAGE), ordered.length > limit)

  const grid = useGridSelection({
    ids: shown.map((group) => group.id),
    onSelectAll: (select) => select(ordered.map((group) => group.id)),
    onOpen: (id) => setOpenKey(groups.find((group) => group.id === id)?.key ?? null),
    onKey: (event, currentId) => {
      // Os botões do quadro ficam com as teclas deles.
      if (event.target instanceof Element && event.target.closest('button, input')) return
      const key = event.key.toLowerCase()
      if (event.key === 'Enter') {
        event.preventDefault()
        decideFromGrid('accept', undefined, currentId)
      } else if (key === 's') {
        event.preventDefault()
        decideFromGrid('no_tag', undefined, currentId)
      } else if (/^[1-9]$/.test(key) && Number(key) <= ALTERNATIVE_KEYS) {
        event.preventDefault()
        decideFromGrid('alternative', Number(key) - 1, currentId)
      }
    },
  })
  const { selected, clearSelection, currentId } = grid
  const selectedGroups = groups.filter((group) => selected.has(group.id))
  const openGroup = groups.find((group) => group.key === openKey) ?? null

  // Os grupos que a tecla alcança: a seleção inteira ou, sem ela, o grupo com o foco.
  const targets = (focusedId: number | null) => {
    if (selectedGroups.length > 0) return selectedGroups
    const focused = groups.find((group) => group.id === focusedId)
    return focused ? [focused] : []
  }

  // Decide pelos grupos da tecla ou do botão. A troca por alternativa vale para um grupo só.
  const decideFromGrid = async (
    decision: ReviewDecision,
    alternativeIndex: number | undefined,
    focusedId: number | null,
  ) => {
    const chosen = targets(focusedId).filter(hasOpenMedia)
    const [only] = chosen
    if (!only) return
    if (decision === 'alternative') {
      const tag = alternativeIndex === undefined ? undefined : only.alternatives[alternativeIndex]
      if (chosen.length === 1 && tag) await decideOne(only, decision, tag)
      return
    }
    if (chosen.length === 1) {
      await decideOne(only, decision)
      return
    }
    // O lote aceita os grupos que não pedem nome nem complemento e conta os que ficaram de fora.
    const batch =
      decision === 'accept'
        ? chosen.filter((group) => !needsName(group) && !asksComplement(group))
        : chosen
    setLeftOut(chosen.length - batch.length)
    await decideGroups(batch, decision, {})
  }

  // A decisão sobre um grupo: o que pede complemento abre o grupo, onde o campo está.
  const decideOne = async (group: ReviewGroup, decision: ReviewDecision, tag?: string) => {
    if (decision === 'accept' && asksComplement(group)) {
      setOpenKey(group.key)
      return
    }
    await requestDecision(group, decision, { tag })
  }

  const decideGroups = async (
    chosen: ReviewGroup[],
    decision: ReviewDecision,
    extra: DecisionExtra,
  ) => {
    const done = await decisions.decideGroups(chosen, decision, extra)
    if (done) clearSelection()
    return done
  }

  // Um grupo de tag nova espera o nome da filha antes de ser aceito; os outros decidem na hora.
  const requestDecision = async (
    group: ReviewGroup,
    decision: ReviewDecision,
    extra: DecisionExtra,
  ) => {
    if (decision === 'accept' && needsName(group) && !extra.newTagName) {
      setNaming(group)
      return
    }
    setLeftOut(0)
    await decideGroups([group], decision, extra)
  }

  const confirmName = async (name: string) => {
    if (!naming) return
    const done = await decisions.decideGroups(
      [naming],
      'accept',
      { newTagName: name },
      {
        quiet: true,
      },
    )
    if (done) {
      setNaming(null)
      clearSelection()
    }
  }

  // Ctrl+Z (Cmd+Z) vale na página inteira, menos nos diálogos e nos campos de texto, que têm o
  // desfazer deles.
  const onUndoKey = useEffectEvent(decisions.undoLast)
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

  const closeGroup = () => {
    const returnTo = currentId
    setOpenKey(null)
    requestAnimationFrame(() => {
      if (returnTo !== null) grid.focusTile(returnTo)
    })
  }

  return (
    <div className="flex flex-col gap-3">
      {/* Faixa fixa: os atalhos ou, com seleção, as ações sobre ela */}
      <div className="sticky top-(--top-bar-height) z-30 flex min-h-13 items-center bg-background">
        {selectedGroups.length > 0 ? (
          <SelectionBar placement="slot" className="flex flex-wrap items-center gap-2">
            <span className="tabular-nums">
              {formatCount(selectedGroups.length, 'grupo selecionado', 'grupos selecionados')}
            </span>
            <div className="flex flex-wrap gap-1.5">
              <Button
                variant="outline"
                size="sm"
                disabled={decisions.busy}
                onClick={() => void decideFromGrid('accept', undefined, currentId)}
              >
                Aceitar <Kbd>Enter</Kbd>
              </Button>
              <Button
                variant="outline"
                size="sm"
                disabled={decisions.busy}
                onClick={() => void decideFromGrid('no_tag', undefined, currentId)}
              >
                Sem tag <Kbd>S</Kbd>
              </Button>
            </div>
            <div className="ml-auto flex flex-wrap gap-1.5">
              <Button variant="outline" size="sm" onClick={clearSelection}>
                Limpar seleção <Kbd>Esc</Kbd>
              </Button>
            </div>
          </SelectionBar>
        ) : (
          <ReviewShortcutLegend />
        )}
      </div>

      {/* Grupos que ficaram fora do lote */}
      {leftOut > 0 && (
        <Alert>
          <AlertDescription>
            {formatCount(leftOut, 'grupo ficou', 'grupos ficaram')} de fora: pede nome de tag nova
            ou complemento. Decida {leftOut === 1 ? 'esse grupo' : 'esses grupos'} um a um.
            <Button variant="link" onClick={() => setLeftOut(0)}>
              Fechar
            </Button>
          </AlertDescription>
        </Alert>
      )}

      {/* Aba vazia */}
      {groups.length === 0 && (
        <p className="text-sm text-muted-foreground">{SITUATION_EMPTY[situation]}</p>
      )}

      {/* Grade de grupos */}
      <div {...grid.listProps} aria-label="Grupos da revisão" className="flex flex-col gap-5">
        {shownSections.map((section) => (
          <section
            key={section.key}
            role="group"
            aria-label={section.title}
            className="flex flex-col gap-2"
          >
            <h2 className="font-heading text-sm font-medium first-letter:uppercase">
              {section.title}{' '}
              <span className="font-normal text-muted-foreground">
                · {formatCount(section.groups.length, 'grupo', 'grupos')}
              </span>
            </h2>
            <div className="grid grid-cols-[repeat(auto-fill,minmax(15rem,1fr))] gap-3">
              {section.groups.map((group) => (
                <ReviewGroupCell
                  key={group.key}
                  group={group}
                  tile={grid.tileProps(group.id)}
                  disabled={decisions.busy}
                  onOpen={() => setOpenKey(group.key)}
                  onDecide={(decision, tag) => void decideOne(group, decision, tag)}
                  onRevert={() => void decisions.revertGroups([group])}
                />
              ))}
            </div>
          </section>
        ))}
      </div>

      {/* Fim da lista: o sentinela pede os próximos grupos ao aparecer */}
      {ordered.length > limit && (
        <div ref={loadMore} className="text-center text-sm text-muted-foreground">
          Mostrando {shown.length} de {ordered.length} grupos.
        </div>
      )}

      {/* Grupo aberto */}
      {openGroup && (
        <ReviewGroupDialog
          group={openGroup}
          busy={decisions.busy}
          onDecide={(decision, extra) => requestDecision(openGroup, decision, extra)}
          onRevert={() => void decisions.revertGroups([openGroup])}
          onClose={closeGroup}
        />
      )}

      {/* Nome da tag nova */}
      {naming?.new_tag && (
        <NewTagNameDialog
          branch={naming.new_tag.branch}
          suggestedName={naming.new_tag.name}
          pending={decisions.busy}
          error={decisions.error?.message ?? null}
          onConfirm={(name) => void confirmName(name)}
          onClose={() => {
            setNaming(null)
            decisions.resetError()
          }}
        />
      )}
    </div>
  )
}
