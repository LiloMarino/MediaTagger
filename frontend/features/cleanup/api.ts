import {
  type InfiniteData,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'

import { ApiError, apiFetch } from '@/shared/api/client'
import type { JobInfo } from '@/shared/api/jobs'
import type { components } from '@/shared/api/schema'

export type CleanupSummary = components['schemas']['CleanupSummary']
export type CleanupDaysPage = components['schemas']['CleanupDaysPage']
export type CleanupDay = CleanupDaysPage['days'][number]
export type CleanupPhoto = CleanupDay['photos'][number]
export type CleanupPreview = components['schemas']['CleanupPreview']
type CleanupPreviewChanged = components['schemas']['CleanupPreviewChanged']
type SetDecisionRequest = components['schemas']['SetDecisionRequest']
type DiscardRequest = components['schemas']['DiscardRequest']

const SUMMARY_KEY = ['cleanup', 'summary']
const DAYS_KEY = ['cleanup', 'days']
const PREVIEW_KEY = ['cleanup', 'preview']
// Cada "Mostrar mais dias" traz este tanto de dias.
const DAYS_PAGE_SIZE = 3

export function useCleanupSummary() {
  return useQuery({
    queryKey: SUMMARY_KEY,
    queryFn: () => apiFetch<CleanupSummary>('/cleanup/summary'),
  })
}

// Os dias vêm por página: a próxima só é pedida quando a pessoa pede.
export function useCleanupDays() {
  return useInfiniteQuery({
    queryKey: DAYS_KEY,
    queryFn: ({ pageParam }) =>
      apiFetch<CleanupDaysPage>(`/cleanup/days?offset=${pageParam}&limit=${DAYS_PAGE_SIZE}`),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => {
      const loaded = pages.reduce((sum, page) => sum + page.days.length, 0)
      return loaded < last.total_days ? loaded : undefined
    },
  })
}

// A foto sai ao descartar quando foi decidida para sair ou, sem decisão, quando o app a sugere.
function isMarked(decision: CleanupPhoto['decision'], reason: CleanupPhoto['reason']) {
  return decision === 'discard' || (decision === null && reason !== null)
}

// A decisão aparece na tela antes da resposta do servidor; se o servidor recusar, a lista é lida
// de novo.
export function useSetDecision() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (request: SetDecisionRequest) =>
      apiFetch<void>('/cleanup/decisions', { method: 'POST', body: JSON.stringify(request) }),
    onMutate: async (request) => {
      await queryClient.cancelQueries({ queryKey: DAYS_KEY })
      const chosen = new Set(request.item_ids)
      queryClient.setQueryData<InfiniteData<CleanupDaysPage>>(
        DAYS_KEY,
        (data) =>
          data && {
            ...data,
            pages: data.pages.map((page) => ({
              ...page,
              days: page.days.map((day) => ({
                ...day,
                photos: day.photos.map((photo) =>
                  chosen.has(photo.item_id)
                    ? {
                        ...photo,
                        decision: request.decision,
                        marked: isMarked(request.decision, photo.reason),
                      }
                    : photo,
                ),
              })),
            })),
          },
      )
    },
    onError: () => queryClient.invalidateQueries({ queryKey: DAYS_KEY }),
    onSettled: () => queryClient.invalidateQueries({ queryKey: SUMMARY_KEY }),
  })
}

// Refaz só a sugestão do app, com o limite de nitidez de agora e os sinais já guardados.
export function useRemark() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => apiFetch<void>('/cleanup/remark', { method: 'POST' }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['cleanup'] }),
  })
}

// Calcula, em segundo plano, os sinais das fotos inventariadas antes da Limpeza.
export function useCalculateSignals() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => apiFetch<JobInfo>('/cleanup/signals', { method: 'POST' }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['jobs'] }),
  })
}

// A prévia só existe com a janela aberta e é lida de novo a cada abertura.
export function useDiscardPreview(enabled: boolean) {
  return useQuery({
    queryKey: PREVIEW_KEY,
    queryFn: () => apiFetch<CleanupPreview>('/cleanup/preview', { method: 'POST' }),
    enabled,
    gcTime: 0,
    refetchOnWindowFocus: false,
    retry: false,
  })
}

// A prévia nova que a 409 traz quando a prévia vista já não vale; `null` em qualquer outro erro.
function changedPreview(error: Error): CleanupPreview | null {
  if (!(error instanceof ApiError) || error.status !== 409) return null
  const body = error.body as Partial<CleanupPreviewChanged> | undefined
  return body?.preview ?? null
}

export function isPreviewChanged(error: Error | null): boolean {
  return error !== null && changedPreview(error) !== null
}

export function useDiscardMarked() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (request: DiscardRequest) =>
      apiFetch<JobInfo>('/cleanup/discard', { method: 'POST', body: JSON.stringify(request) }),
    onSuccess: () =>
      Promise.all(
        ['cleanup', 'jobs', 'history', 'inventory'].map((key) =>
          queryClient.invalidateQueries({ queryKey: [key] }),
        ),
      ),
    onError: (error) => {
      const preview = changedPreview(error)
      if (preview) queryClient.setQueryData(PREVIEW_KEY, preview)
    },
  })
}
