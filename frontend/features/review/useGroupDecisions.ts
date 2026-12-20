import { useRef } from 'react'
import { toast } from 'sonner'

import {
  type ReviewDecision,
  type ReviewGroup,
  useDecideGroup,
  useRevertGroup,
} from '@/shared/api/review'
import { formatCount } from '@/shared/lib/format'
import { UNDO_TOAST_MS } from '@/shared/lib/undoToast'

export type DecisionExtra = {
  // A alternativa escolhida, em `alternative`.
  tag?: string
  // O nome da filha da tag nova ou o complemento do tipo, em `accept`.
  newTagName?: string
}

// O aviso de cada decisão, no singular e no plural.
const DECISION_TOASTS: Record<ReviewDecision, [singular: string, plural: string]> = {
  accept: ['grupo aceito', 'grupos aceitos'],
  alternative: ['grupo com a tag trocada', 'grupos com a tag trocada'],
  no_tag: ['grupo sem tag', 'grupos sem tag'],
}

// Os grupos que uma decisão alterou: o Ctrl+Z e o "Desfazer" do aviso devolvem cada um ao estado
// de antes da decisão.
type DecisionBatch = { keys: string[] }

// As decisões da Revisão sobre grupos, com o aviso "Desfazer" e a pilha que o Ctrl+Z desempilha.
// A pilha vale enquanto a tela está aberta; o desfazer lê o grupo inteiro, todas as mídias dele.
export function useGroupDecisions() {
  const decide = useDecideGroup()
  const revert = useRevertGroup()
  // Os lotes decididos nesta tela, do mais antigo ao mais novo.
  const batches = useRef<DecisionBatch[]>([])

  const revertKeys = async (keys: string[]) => {
    for (const key of keys) await revert.mutateAsync({ group: key, filter: 'all' })
  }

  const undoBatch = async (batch: DecisionBatch) => {
    const index = batches.current.indexOf(batch)
    if (index === -1) return
    batches.current.splice(index, 1)
    try {
      await revertKeys(batch.keys)
      toast(`Decisão desfeita em ${formatCount(batch.keys.length, 'grupo', 'grupos')}`)
    } catch (error) {
      toast.error(error instanceof Error ? error.message : 'Não foi possível desfazer.')
    }
  }

  const undoLast = () => {
    const last = batches.current.at(-1)
    if (last) void undoBatch(last)
  }

  // Decide por cada grupo, um de cada vez, e avisa com o "Desfazer" do lote; só entram no lote os
  // grupos em que alguma mídia mudou. Devolve se a decisão foi gravada.
  const decideGroups = async (
    groups: ReviewGroup[],
    decision: ReviewDecision,
    extra: DecisionExtra = {},
    options: { quiet?: boolean } = {},
  ) => {
    const changed: string[] = []
    try {
      for (const group of groups) {
        const result = await decide.mutateAsync({
          target: { group: group.key, filter: 'pending' },
          decision,
          tag: extra.tag,
          newTagName: extra.newTagName,
        })
        if (result.changed > 0) changed.push(group.key)
      }
    } catch (error) {
      if (!options.quiet) toast.error(error instanceof Error ? error.message : 'Falhou.')
      return false
    }
    if (changed.length === 0) return true
    const batch: DecisionBatch = { keys: changed }
    batches.current.push(batch)
    const [singular, plural] = DECISION_TOASTS[decision]
    toast(formatCount(changed.length, singular, plural), {
      duration: UNDO_TOAST_MS,
      action: { label: 'Desfazer', onClick: () => void undoBatch(batch) },
    })
    return true
  }

  // Devolve os grupos decididos à aba de antes.
  const revertGroups = async (groups: ReviewGroup[]) => {
    try {
      await revertKeys(groups.map((group) => group.key))
      toast(`${formatCount(groups.length, 'grupo devolvido', 'grupos devolvidos')} para a revisão`)
    } catch (error) {
      toast.error(error instanceof Error ? error.message : 'Não foi possível desfazer.')
    }
  }

  return {
    decideGroups,
    revertGroups,
    undoLast,
    busy: decide.isPending || revert.isPending,
    error: decide.error,
    resetError: decide.reset,
  }
}
