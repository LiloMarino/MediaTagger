const NUMBER = new Intl.NumberFormat('pt-BR')

export function formatNumber(value: number) {
  return NUMBER.format(value)
}

// "1 foto", "10 fotos": o singular vale só para 1.
export function formatCount(count: number, singular: string, plural: string) {
  return `${formatNumber(count)} ${count === 1 ? singular : plural}`
}

// "10 fotos e 1 vídeo"
export function formatMediaCounts(photos: number, videos: number) {
  return `${formatCount(photos, 'foto', 'fotos')} e ${formatCount(videos, 'vídeo', 'vídeos')}`
}

// Os arquivos que não são foto nem vídeo ficam fora do fluxo: só são contados.
export function formatOtherFiles(others: number) {
  return `${formatCount(others, 'outro arquivo', 'outros arquivos')} (documentos e o resto), só contados e fora do fluxo.`
}

export function formatPercent(count: number, of: number) {
  return `${Math.round((count / of) * 100)}%`
}

// "160 de 200 (80%)": o tamanho da amostra vai junto de toda contagem.
export function formatProportion(count: number, of: number) {
  if (of === 0) return `${formatNumber(count)} de 0`
  return `${formatNumber(count)} de ${formatNumber(of)} (${formatPercent(count, of)})`
}

const DATE_TIME = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'medium' })

// "10/12/2026 14:32:05"
export function formatDateTime(value: string) {
  return DATE_TIME.format(new Date(value))
}

const DATE_TIME_SHORT = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'short' })

// "10/12/2026 14:32"
export function formatDateTimeShort(value: string) {
  return DATE_TIME_SHORT.format(new Date(value))
}

const BYTES_PER_KB = 1024
const BYTES_PER_MB = 1024 ** 2
const BYTES_PER_GB = 1024 ** 3
const DECIMAL = new Intl.NumberFormat('pt-BR', {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
})

// "1,4 GB"; abaixo de 1 GB o tamanho vem em MB inteiros: "850 MB"; abaixo de 1 MB, em KB: "263 KB".
export function formatSize(bytes: number) {
  if (bytes >= BYTES_PER_GB) return `${DECIMAL.format(bytes / BYTES_PER_GB)} GB`
  if (bytes < BYTES_PER_MB) return `${formatNumber(Math.round(bytes / BYTES_PER_KB))} KB`
  return `${formatNumber(Math.round(bytes / BYTES_PER_MB))} MB`
}

const SECONDS_PER_MINUTE = 60
const MINUTES_PER_HOUR = 60

// "~45 s", "~12 min", "~1 h 20 min": o tempo que falta, sem falsa precisão.
export function formatDuration(seconds: number) {
  if (seconds < SECONDS_PER_MINUTE) return `~${Math.max(Math.round(seconds), 1)} s`
  const minutes = Math.round(seconds / SECONDS_PER_MINUTE)
  if (minutes < MINUTES_PER_HOUR) return `~${minutes} min`
  const hours = Math.floor(minutes / MINUTES_PER_HOUR)
  const rest = minutes % MINUTES_PER_HOUR
  return rest === 0 ? `~${hours} h` : `~${hours} h ${rest} min`
}

// "0:42", "1:05", "1:02:09": a duração de um vídeo, como o relógio de um player mostra.
export function formatClock(seconds: number) {
  const total = Math.max(Math.round(seconds), 0)
  const hours = Math.floor(total / (SECONDS_PER_MINUTE * MINUTES_PER_HOUR))
  const minutes = Math.floor(total / SECONDS_PER_MINUTE) % MINUTES_PER_HOUR
  const rest = String(total % SECONDS_PER_MINUTE).padStart(2, '0')
  if (hours === 0) return `${minutes}:${rest}`
  return `${hours}:${String(minutes).padStart(2, '0')}:${rest}`
}

// "3,2 s por foto": o ritmo médio de uma unidade.
export function formatPace(secondsPerItem: number, unit: string) {
  return `${DECIMAL.format(secondsPerItem)} s por ${unit}`
}

const DATE = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short' })

// "10/12/2026"
export function formatDate(value: string) {
  return DATE.format(new Date(value))
}

const DAY = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'full' })

// "terça-feira, 5 de março de 2024": o dia chega como "2024-03-05", sem fuso.
export function formatDay(day: string) {
  return DAY.format(new Date(`${day}T00:00:00`))
}
