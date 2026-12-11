import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import type { components } from '@/api/schema'

import { ApiError, apiFetch } from './client'
import type { JobInfo } from './jobs'

export type SidecarPreview = components['schemas']['SidecarPreview']
export type SidecarTagCount = SidecarPreview['tags'][number]
type SidecarsPreviewChanged = components['schemas']['SidecarsPreviewChanged']
type WriteSidecarsRequest = components['schemas']['WriteSidecarsRequest']

const PREVIEW_KEY = ['apply', 'sidecars', 'preview']

// A prévia é uma consulta que muda de valor só quando a execução a invalida: o foco da janela não
// a refaz debaixo de quem está conferindo.
export function useSidecarsPreview(enabled: boolean) {
  return useQuery({
    queryKey: PREVIEW_KEY,
    queryFn: () => apiFetch<SidecarPreview>('/apply/sidecars/preview', { method: 'POST' }),
    enabled,
    refetchOnWindowFocus: false,
    retry: false,
  })
}

// A prévia nova que a 409 traz quando a prévia vista já não vale; `null` em qualquer outro erro.
function changedPreview(error: Error): SidecarPreview | null {
  if (!(error instanceof ApiError) || error.status !== 409) return null
  const body = error.body as Partial<SidecarsPreviewChanged> | undefined
  return body?.preview ?? null
}

export function useWriteSidecars() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (request: WriteSidecarsRequest) =>
      apiFetch<JobInfo>('/apply/sidecars', { method: 'POST', body: JSON.stringify(request) }),
    onSuccess: () =>
      Promise.all(
        ['apply', 'jobs', 'history'].map((key) =>
          queryClient.invalidateQueries({ queryKey: [key] }),
        ),
      ),
    onError: (error) => {
      const preview = changedPreview(error)
      if (preview) queryClient.setQueryData(PREVIEW_KEY, preview)
    },
  })
}

export function isSidecarsPreviewChanged(error: Error | null): boolean {
  return error !== null && changedPreview(error) !== null
}
