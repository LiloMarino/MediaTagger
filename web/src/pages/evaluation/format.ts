const NUMBER = new Intl.NumberFormat('pt-BR')
const ONE_DECIMAL = new Intl.NumberFormat('pt-BR', {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
})
const DATE = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'short' })

export function formatNumber(value: number) {
  return NUMBER.format(value)
}

export function formatPercent(count: number, of: number) {
  return `${Math.round((count / of) * 100)}%`
}

// "160 de 200 (80%)": o tamanho da amostra vai junto de toda contagem.
export function formatProportion(count: number, of: number) {
  if (of === 0) return `${formatNumber(count)} de 0`
  return `${formatNumber(count)} de ${formatNumber(of)} (${formatPercent(count, of)})`
}

export function formatSeconds(seconds: number) {
  return `${ONE_DECIMAL.format(seconds)} s`
}

export function formatDate(iso: string) {
  return DATE.format(new Date(iso))
}

// "4.350 fotos × 9,8 s ≈ 11,8 horas"; abaixo de uma hora, a conta sai em minutos.
export function formatProjection(photos: number, meanSeconds: number, hours: number) {
  const product = `${formatNumber(photos)} fotos × ${formatSeconds(meanSeconds)}`
  if (hours < 1) {
    const minutes = Math.round(hours * 60)
    if (minutes < 1) return `${product}: menos de 1 minuto`
    return `${product} ≈ ${minutes} ${minutes === 1 ? 'minuto' : 'minutos'}`
  }
  const unit = ONE_DECIMAL.format(hours) === ONE_DECIMAL.format(1) ? 'hora' : 'horas'
  return `${product} ≈ ${ONE_DECIMAL.format(hours)} ${unit}`
}
