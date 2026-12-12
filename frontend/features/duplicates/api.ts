import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { ApiError, apiFetch } from '@/shared/api/client'
import type { JobInfo } from '@/shared/api/jobs'
import type { components } from '@/shared/api/schema'

export type DuplicateMovePreview = components['schemas']['DuplicateMovePreview']
export type DuplicateMoveItem = DuplicateMovePreview['items'][number]
type DuplicatesPreviewChanged = components['schemas']['DuplicatesPreviewChanged']
type MoveDuplicatesRequest = components['schemas']['MoveDuplicatesRequest']

const PREVIEW_KEY = ['duplicates', 'preview']

// A prévia é uma consulta que muda de valor só quando a execução a invalida: o foco da janela não
// a refaz debaixo da seleção da pessoa.
export function useDuplicatesPreview(enabled: boolean) {
  return useQuery({
    queryKey: PREVIEW_KEY,
    queryFn: () => apiFetch<DuplicateMovePreview>('/duplicates/preview', { method: 'POST' }),
    enabled,
    refetchOnWindowFocus: false,
    retry: false,
  })
}

// A prévia nova que a 409 traz quando a prévia vista já não vale; `null` em qualquer outro erro.
function changedPreview(error: Error): DuplicateMovePreview | null {
  if (!(error instanceof ApiError) || error.status !== 409) return null
  const body = error.body as Partial<DuplicatesPreviewChanged> | undefined
  return body?.preview ?? null
}

export function useMoveDuplicates() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (request: MoveDuplicatesRequest) =>
      apiFetch<JobInfo>('/duplicates/move', { method: 'POST', body: JSON.stringify(request) }),
    onSuccess: () =>
      Promise.all(
        ['duplicates', 'inventory', 'jobs', 'history'].map((key) =>
          queryClient.invalidateQueries({ queryKey: [key] }),
        ),
      ),
    onError: (error) => {
      const preview = changedPreview(error)
      if (preview) queryClient.setQueryData(PREVIEW_KEY, preview)
    },
  })
}

export function isPreviewChanged(error: Error | null): boolean {
  return error !== null && changedPreview(error) !== null
}
