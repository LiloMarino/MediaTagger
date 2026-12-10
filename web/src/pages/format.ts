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
