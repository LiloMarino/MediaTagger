import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { ApiError, apiFetch } from '@/shared/api/client'
import { invalidateAfter, PREVIEW_META } from '@/shared/api/invalidation'
import type { JobInfo } from '@/shared/api/jobs'
import type { components } from '@/shared/api/schema'

export type TrashContents = components['schemas']['TrashContents']
export type TrashGroup = TrashContents['groups'][number]
export type TrashItem = TrashGroup['items'][number]
export type RestorePreview = components['schemas']['RestorePreview']
export type EmptyPreview = components['schemas']['EmptyPreview']

export function thumbnailSrc(item: TrashItem): string {
  return `/api/trash/items/${item.operation_id}/thumbnail`
}

export function zoomSrc(item: TrashItem): string {
  return `/api/trash/items/${item.operation_id}/zoom`
}

// O arquivo que o player toca; a foto não tem.
export function videoSrc(item: TrashItem): string | undefined {
  return item.media_kind === 'video' ? `/api/trash/items/${item.operation_id}/video` : undefined
}

type RestorePreviewChanged = components['schemas']['RestorePreviewChanged']
type EmptyPreviewChanged = components['schemas']['EmptyPreviewChanged']

// Com um trabalho rodando a lixeira muda a cada arquivo: a lista espera ele terminar e é lida de
// novo quando ele acaba.
export function useTrash(enabled: boolean) {
  return useQuery({
    queryKey: ['trash', 'items'],
    queryFn: () => apiFetch<TrashContents>('/trash/items'),
    enabled,
  })
}

// As prévias leem o disco de agora: não são guardadas entre aberturas do diálogo.
export function useRestorePreview(operationIds: TrashItem['operation_id'][]) {
  return useQuery({
    queryKey: ['trash', 'restore-preview', operationIds],
    meta: PREVIEW_META,
    queryFn: () =>
      apiFetch<RestorePreview>('/trash/restore/preview', {
        method: 'POST',
        body: JSON.stringify({ operation_ids: operationIds }),
      }),
    gcTime: 0,
    refetchOnWindowFocus: false,
    retry: false,
  })
}

export function useEmptyPreview() {
  return useQuery({
    queryKey: ['trash', 'empty-preview'],
    meta: PREVIEW_META,
    queryFn: () => apiFetch<EmptyPreview>('/trash/empty/preview', { method: 'POST' }),
    gcTime: 0,
    refetchOnWindowFocus: false,
    retry: false,
  })
}

// A prévia nova que a 409 traz quando a prévia vista já não vale; `null` em qualquer outro erro.
function changedPreview<T extends RestorePreview | EmptyPreview>(error: Error): T | null {
  if (!(error instanceof ApiError) || error.status !== 409) return null
  const body = error.body as Partial<RestorePreviewChanged | EmptyPreviewChanged> | undefined
  return (body?.preview as T | undefined) ?? null
}

export function isPreviewChanged(error: Error | null): boolean {
  return error !== null && changedPreview(error) !== null
}

export function useRestore(operationIds: TrashItem['operation_id'][]) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (fingerprint: RestorePreview['fingerprint']) =>
      apiFetch<JobInfo>('/trash/restore', {
        method: 'POST',
        body: JSON.stringify({ operation_ids: operationIds, fingerprint }),
      }),
    onSuccess: () => invalidateAfter(queryClient, 'moveFiles'),
    onError: (error) => {
      const preview = changedPreview<RestorePreview>(error)
      if (preview) {
        queryClient.setQueryData(['trash', 'restore-preview', operationIds], preview)
      }
    },
  })
}

export function useEmptyTrash() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (fingerprint: EmptyPreview['fingerprint']) =>
      apiFetch<JobInfo>('/trash/empty', { method: 'POST', body: JSON.stringify({ fingerprint }) }),
    onSuccess: () => invalidateAfter(queryClient, 'moveFiles'),
    onError: (error) => {
      const preview = changedPreview<EmptyPreview>(error)
      if (preview) queryClient.setQueryData(['trash', 'empty-preview'], preview)
    },
  })
}
