const PHASH_BITS = 64

// Quantos bits o mínimo da busca pode aceitar: 16 de 64 é a semelhança de 75%.
export const MAX_PHASH_LIMIT = 16

// A semelhança de uma parecida com `bits` de diferença; espelha `similarity_percent` do backend
// (`100 * (1 - bits / 64)` arredondada e limitada a 99%, porque o conteúdo difere).
function perceptualPercent(bits: number) {
  return Math.min(99, Math.round(100 * (1 - bits / PHASH_BITS)))
}

// As posições da escala, da menor semelhança à maior: de 75% (16 bits) a 99% (0 bit) vêm as
// parecidas, e o 100% fecha a escala (só a idêntica). O slider e o corte da seleção andam por elas.
export const SCALE = [
  ...Array.from({ length: MAX_PHASH_LIMIT + 1 }, (_, index) =>
    perceptualPercent(MAX_PHASH_LIMIT - index),
  ),
  100,
]

// A última posição que uma alça de mínimo alcança: o 100% fica só para o máximo.
export const LAST_MINIMUM_INDEX = MAX_PHASH_LIMIT

export function percentAt(index: number) {
  return SCALE[index] ?? 100
}

// Os bits do limite de pHash da posição `index` (que vai de 0 a `LAST_MINIMUM_INDEX`).
export function bitsAt(index: number) {
  return MAX_PHASH_LIMIT - index
}

// A posição do limite de `bits` (de 0 a 16, a faixa que o servidor aceita).
export function indexOfBits(bits: number) {
  return MAX_PHASH_LIMIT - bits
}

// A maior posição que não passa de `percent`.
export function indexOfPercent(percent: number) {
  return SCALE.findLastIndex((position) => position <= percent)
}
