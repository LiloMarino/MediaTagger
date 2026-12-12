import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { ApiError, apiFetch } from '@/shared/api/client'
import type { JobInfo } from '@/shared/api/jobs'
import type { components } from '@/shared/api/schema'

export type ApplyPreview = components['schemas']['ApplyPreview']
export type SidecarTagCount = ApplyPreview['sidecars']['tags'][number]
export type ApplyCheck = components['schemas']['ApplyCheck']
type ApplyPreviewChanged = components['schemas']['ApplyPreviewChanged']
type ApplyRequest = components['schemas']['ApplyRequest']

const PREVIEW_KEY = ['apply', 'preview']

// A prévia é uma consulta que muda de valor só quando a execução a invalida: o foco da janela não
// a refaz debaixo de quem está conferindo.
export function useApplyPreview(enabled: boolean) {
  return useQuery({
    queryKey: PREVIEW_KEY,
    queryFn: () => apiFetch<ApplyPreview>('/apply/preview', { method: 'POST' }),
    enabled,
    refetchOnWindowFocus: false,
    retry: false,
  })
}

// A prévia nova que a 409 traz quando a prévia vista já não vale; `null` em qualquer outro erro.
function changedPreview(error: Error): ApplyPreview | null {
  if (!(error instanceof ApiError) || error.status !== 409) return null
  const body = error.body as Partial<ApplyPreviewChanged> | undefined
  return body?.preview ?? null
}

export function useApply() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (request: ApplyRequest) =>
      apiFetch<JobInfo>('/apply', {
        method: 'POST',
        body: JSON.stringify(request),
      }),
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

export function isApplyPreviewChanged(error: Error | null): boolean {
  return error !== null && changedPreview(error) !== null
}

// A conferência lê um snapshot novo do banco do digiKam a cada pedido: só roda quando a pessoa
// aperta o botão.
export function useApplyCheck() {
  return useMutation({
    mutationFn: () => apiFetch<ApplyCheck>('/apply/check'),
  })
}
