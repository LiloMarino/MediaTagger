import { formatNumber } from '@/shared/lib/format'

const ONE_DECIMAL = new Intl.NumberFormat('pt-BR', {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
})
const DATE = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'short' })

export function formatSeconds(seconds: number) {
  return `${ONE_DECIMAL.format(seconds)} s`
}

const TWO_DECIMALS = new Intl.NumberFormat('pt-BR', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

// "0,71": a parecença entre dois nomes, de 0 a 1.
export function formatSimilarity(value: number) {
  return TWO_DECIMALS.format(value)
}

export function formatDate(iso: string) {
  return DATE.format(new Date(iso))
}

// "4.350 fotos × 2,4 s ≈ 2,9 horas"; abaixo de uma hora, a conta sai em minutos.
export function formatProjection(photos: number, secondsPerMedia: number, hours: number) {
  const product = `${formatNumber(photos)} fotos × ${formatSeconds(secondsPerMedia)}`
  if (hours < 1) {
    const minutes = Math.round(hours * 60)
    if (minutes < 1) return `${product}: menos de 1 minuto`
    return `${product} ≈ ${minutes} ${minutes === 1 ? 'minuto' : 'minutos'}`
  }
  const unit = ONE_DECIMAL.format(hours) === ONE_DECIMAL.format(1) ? 'hora' : 'horas'
  return `${product} ≈ ${ONE_DECIMAL.format(hours)} ${unit}`
}
