import type { Query, QueryClient } from '@tanstack/react-query'

// As telas que cada ação pode mudar, pelo primeiro item da chave das consultas. Uma ação que
// mexe em arquivo ou em grupo atualiza tudo o que mostra o que ela mudou.
const AFFECTED_BY = {
  // Busca e decisões sobre os grupos de duplicatas.
  duplicateGroups: ['duplicates', 'inventory', 'cleanup', 'classification', 'history'],
  // Mover cópias para a Lixeira e devolver da Lixeira.
  moveFiles: [
    'duplicates',
    'inventory',
    'cleanup',
    'classification',
    'review',
    'trash',
    'history',
    'apply',
  ],
  // Descartar fotos marcadas na Limpeza.
  cleanupDiscard: [
    'cleanup',
    'duplicates',
    'inventory',
    'classification',
    'trash',
    'history',
    'apply',
  ],
  // Levar a mídia ao acervo do digiKam.
  apply: ['apply', 'inventory', 'duplicates', 'cleanup', 'classification', 'review', 'history'],
  // Desfazer uma execução do Histórico.
  historyUndo: [
    'history',
    'inventory',
    'duplicates',
    'cleanup',
    'classification',
    'review',
    'apply',
    'trash',
  ],
} as const

export type Action = keyof typeof AFFECTED_BY

// A prévia de um diálogo (`meta: { preview: true }`) lê o disco de agora e vale só enquanto o
// diálogo está aberto: nenhuma atualização a refaz.
export const PREVIEW_META = { preview: true } as const

export function isRefreshable(query: Query) {
  return query.meta?.preview !== true
}

// Atualiza as consultas das telas que a ação mudou, menos as prévias de diálogo.
export function invalidateAfter(queryClient: QueryClient, action: Action) {
  const keys: readonly unknown[] = AFFECTED_BY[action]
  return queryClient.invalidateQueries({
    predicate: (query) => keys.includes(query.queryKey[0]) && isRefreshable(query),
  })
}
