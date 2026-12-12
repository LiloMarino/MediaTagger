import { useQuery } from '@tanstack/react-query'

import { apiFetch } from './client'
import type { components } from './schema'

export type LibraryTag = components['schemas']['LibraryTag']

// A árvore de tags do digiKam. Sem o banco escolhido o servidor responde 400 com o motivo.
export function useLibraryTags(enabled: boolean) {
  return useQuery({
    queryKey: ['library', 'tags'],
    queryFn: () => apiFetch<LibraryTag[]>('/library/tags'),
    enabled,
    retry: false,
  })
}
