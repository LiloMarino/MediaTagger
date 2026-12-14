import type { CleanupPhoto, CleanupStateFilter } from './api'

// O motivo que o app dá para sugerir o descarte.
export const REASON_LABELS: Record<NonNullable<CleanupPhoto['reason']>, string> = {
  print: 'Print',
  low_res: 'Resolução baixa',
  blurry: 'Tremida',
}

// O motivo contado ("4 prints", "1 resolução baixa"), no singular e no plural.
export const REASON_COUNTS: Record<
  NonNullable<CleanupPhoto['reason']>,
  [singular: string, plural: string]
> = {
  print: ['print', 'prints'],
  low_res: ['resolução baixa', 'resolução baixa'],
  blurry: ['tremida', 'tremidas'],
}

// O nome de cada aba da grade, na ordem em que aparecem.
export const TAB_LABELS: Record<CleanupStateFilter, string> = {
  all: 'Todas',
  none: 'Sem decisão',
  auto: 'Descartada automaticamente',
  discarded: 'Descartada por você',
  kept: 'Mantida',
}

export const TABS = Object.keys(TAB_LABELS) as CleanupStateFilter[]

// "Você passou por 7 automáticas": o que a aba tem, no singular e no plural.
export const TAB_SUBJECTS: Record<CleanupStateFilter, [singular: string, plural: string]> = {
  all: ['foto', 'fotos'],
  none: ['sem decisão', 'sem decisão'],
  auto: ['automática', 'automáticas'],
  discarded: ['descartada por você', 'descartadas por você'],
  kept: ['mantida', 'mantidas'],
}

// A aba que o endereço pede; qualquer outra coisa abre "Todas".
export function parseTab(value: string | null): CleanupStateFilter {
  return TABS.find((tab) => tab === value) ?? 'all'
}

const DAY = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'full' })
const TIME = new Intl.DateTimeFormat('pt-BR', { timeStyle: 'short' })

// "terça-feira, 5 de março de 2024": o dia chega como "2024-03-05", sem fuso.
export function formatDay(day: string) {
  return DAY.format(new Date(`${day}T00:00:00`))
}

// "14:32"
export function formatTime(value: string) {
  return TIME.format(new Date(value))
}

// O último pedaço do caminho relativo, com a barra do Windows ou a do Linux.
export function baseName(relativePath: string) {
  return relativePath.split(/[\\/]/).at(-1) ?? relativePath
}
