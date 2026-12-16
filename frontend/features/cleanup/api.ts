import {
  type InfiniteData,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'

import { ApiError, apiFetch } from '@/shared/api/client'
import { invalidateAfter, PREVIEW_META } from '@/shared/api/invalidation'
import type { JobInfo } from '@/shared/api/jobs'
import type { components, operations } from '@/shared/api/schema'

export type CleanupSummary = components['schemas']['CleanupSummary']
export type CleanupDaysPage = components['schemas']['CleanupDaysPage']
export type CleanupDay = CleanupDaysPage['days'][number]
export type CleanupPhoto = CleanupDay['photos'][number]

export function zoomSrc(photo: CleanupPhoto): string {
  return `/api/cleanup/items/${photo.item_id}/zoom`
}

// O arquivo que o player toca; a foto não tem.
export function videoSrc(photo: CleanupPhoto): string | undefined {
  return photo.kind === 'video' ? `/api/cleanup/items/${photo.item_id}/video` : undefined
}
type CleanupTabDecision = components['schemas']['CleanupTabDecision']
// A aba da grade: um dos quatro estados da foto, ou todos.
export type CleanupStateFilter = NonNullable<
  NonNullable<operations['get_cleanup_days']['parameters']['query']>['state']
>
export type CleanupPreview = components['schemas']['CleanupPreview']
type CleanupPreviewChanged = components['schemas']['CleanupPreviewChanged']
type SetDecisionRequest = components['schemas']['SetDecisionRequest']
type DiscardRequest = components['schemas']['DiscardRequest']

const SUMMARY_KEY = ['cleanup', 'summary']
const DAYS_KEY = ['cleanup', 'days']
const PREVIEW_KEY = ['cleanup', 'preview']
// Cada página da grade traz este tanto de dias, e a revisão uma a uma, o máximo que a API dá.
const DAYS_PAGE_SIZE = 3
const QUEUE_PAGE_SIZE = 10

export function useCleanupSummary() {
  return useQuery({
    queryKey: SUMMARY_KEY,
    queryFn: () => apiFetch<CleanupSummary>('/cleanup/summary'),
  })
}

// Os dias de uma aba, por página: a próxima é pedida quando o fim da lista aparece na tela.
export function useCleanupDays(state: CleanupStateFilter) {
  return useInfiniteQuery({
    queryKey: [...DAYS_KEY, state],
    queryFn: ({ pageParam }) =>
      apiFetch<CleanupDaysPage>(
        `/cleanup/days?offset=${pageParam}&limit=${DAYS_PAGE_SIZE}&state=${state}`,
      ),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => {
      const loaded = pages.reduce((sum, page) => sum + page.days.length, 0)
      return loaded < last.total_days ? loaded : undefined
    },
  })
}

// A fila da revisão uma a uma: a lista da aba no momento em que a revisão abre. Ela não é lida de
// novo quando as decisões mudam o estado das fotos (a chave fica fora de `cleanup`, que as
// decisões revalidam), e cada página parte do último dia já carregado, que não se desloca quando
// as fotos saem da aba. A fila some do cache ao sair da revisão.
export function useCleanupQueue(state: CleanupStateFilter) {
  return useInfiniteQuery({
    queryKey: ['cleanup-queue', state],
    queryFn: ({ pageParam }) =>
      apiFetch<CleanupDaysPage>(
        `/cleanup/days?limit=${QUEUE_PAGE_SIZE}&state=${state}${pageParam ? `&after=${pageParam}` : ''}`,
      ),
    initialPageParam: '',
    getNextPageParam: (last) =>
      last.days.length < QUEUE_PAGE_SIZE ? undefined : last.days.at(-1)?.day,
    staleTime: Infinity,
    gcTime: 0,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  })
}

// O estado da foto depois de uma decisão: a decisão de quem usa vale; sem decisão, o motivo faz
// dela uma sugestão automática.
export function stateAfter(
  decision: CleanupPhoto['decision'],
  reason: CleanupPhoto['reason'],
): CleanupPhoto['state'] {
  if (decision === 'discard') return 'discarded'
  if (decision === 'keep') return 'kept'
  return reason === null ? 'none' : 'auto'
}

// Todas as fotos de uma aba com a decisão de agora, inclusive as que a rolagem ainda não
// carregou. É uma leitura pedida por uma ação (selecionar a aba, decidir sobre ela), por isso é
// uma mutação: cada chamada lê a aba de novo.
export function useReadTab() {
  return useMutation({
    mutationFn: (state: CleanupStateFilter) =>
      apiFetch<CleanupTabDecision[]>(`/cleanup/decisions?state=${state}`),
  })
}

// A decisão aparece na tela antes da resposta do servidor; a foto que deixa a aba aberta sai
// quando as listas são lidas de novo, e se o servidor recusar elas também são lidas de novo.
export function useSetDecision() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (request: SetDecisionRequest) =>
      apiFetch<void>('/cleanup/decisions', { method: 'POST', body: JSON.stringify(request) }),
    onMutate: async (request) => {
      await queryClient.cancelQueries({ queryKey: DAYS_KEY })
      const chosen = new Set(request.item_ids)
      queryClient.setQueriesData<InfiniteData<CleanupDaysPage>>(
        { queryKey: DAYS_KEY },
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
                        state: stateAfter(request.decision, photo.reason),
                      }
                    : photo,
                ),
              })),
            })),
          },
      )
    },
    onError: () => queryClient.invalidateQueries({ queryKey: DAYS_KEY }),
    onSettled: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: SUMMARY_KEY }),
        queryClient.invalidateQueries({ queryKey: DAYS_KEY }),
      ]),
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
    meta: PREVIEW_META,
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
    onSuccess: () => invalidateAfter(queryClient, 'cleanupDiscard'),
    onError: (error) => {
      const preview = changedPreview(error)
      if (preview) queryClient.setQueryData(PREVIEW_KEY, preview)
    },
  })
}
