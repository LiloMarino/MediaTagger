import type { OperationInfo } from '@/shared/api/history'

// O que acompanha o caminho de cada tipo de operação no relatório e no desfazer.
export const ROLE_SUFFIX: Record<OperationInfo['role'], string> = {
  media: '',
  sidecar: ' (sidecar)',
  sidecar_write: ' (tags no sidecar)',
  purge: ' (apagado da lixeira)',
  keep: ' (decisão de manter)',
}
