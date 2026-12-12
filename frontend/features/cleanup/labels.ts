import type { CleanupPhoto } from './api'

// O motivo que o app dá para sugerir o descarte.
export const REASON_LABELS: Record<NonNullable<CleanupPhoto['reason']>, string> = {
  print: 'Print',
  blurry: 'Tremida',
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
