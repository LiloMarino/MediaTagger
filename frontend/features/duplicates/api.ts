import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { ApiError, apiFetch } from '@/shared/api/client'
import { invalidateAfter } from '@/shared/api/invalidation'
import type { JobInfo } from '@/shared/api/jobs'
import type { components } from '@/shared/api/schema'

export type DuplicateMovePreview = components['schemas']['DuplicateMovePreview']
export type DuplicateMoveItem = DuplicateMovePreview['items'][number]
export type DuplicateGroupsPage = components['schemas']['DuplicateGroupsPage']
export type DuplicateGroup = DuplicateGroupsPage['groups'][number]
export type GroupMember = DuplicateGroup['members'][number]
type DuplicatesPreviewChanged = components['schemas']['DuplicatesPreviewChanged']
type MoveDuplicatesRequest = components['schemas']['MoveDuplicatesRequest']
type ChangeReferenceRequest = components['schemas']['ChangeReferenceRequest']
type ItemIdsRequest = components['schemas']['ItemIdsRequest']
export type KeptMediaList = components['schemas']['KeptMediaList']
export type KeptMedia = KeptMediaList['items'][number]

const PREVIEW_KEY = ['duplicates', 'preview']
const GROUPS_KEY = ['duplicates', 'groups']
const KEPT_KEY = ['duplicates', 'kept']
const GROUPS_PAGE_SIZE = 10
const LIVE_INTERVAL_MS = 1000

// A prévia é uma consulta que muda de valor só quando a execução a invalida: o foco da janela não
// a refaz debaixo da seleção da pessoa. Com uma execução rodando (`live`), ela é lida a cada segundo
// e as cópias que saíram deixam a prévia.
export function useDuplicatesPreview(enabled: boolean, live = false) {
  return useQuery({
    queryKey: PREVIEW_KEY,
    queryFn: () => apiFetch<DuplicateMovePreview>('/duplicates/preview', { method: 'POST' }),
    enabled,
    refetchInterval: live ? LIVE_INTERVAL_MS : false,
    refetchOnWindowFocus: false,
    retry: false,
  })
}

// Os grupos vêm por página: a próxima só é pedida quando a pessoa pede. Com uma execução rodando
// (`live`), as páginas carregadas são lidas a cada segundo e a cópia que saiu some da lista.
export function useDuplicateGroups(enabled: boolean, live = false) {
  return useInfiniteQuery({
    queryKey: GROUPS_KEY,
    queryFn: ({ pageParam }) =>
      apiFetch<DuplicateGroupsPage>(
        `/duplicates/groups?offset=${pageParam}&limit=${GROUPS_PAGE_SIZE}`,
      ),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => {
      const loaded = pages.reduce((sum, page) => sum + page.groups.length, 0)
      return loaded < last.total ? loaded : undefined
    },
    enabled,
    refetchInterval: live ? LIVE_INTERVAL_MS : false,
    refetchOnWindowFocus: false,
  })
}

// As mídias que a pessoa decidiu manter, fora de qualquer grupo.
export function useKeptMedia(enabled: boolean, live = false) {
  return useQuery({
    queryKey: KEPT_KEY,
    queryFn: () => apiFetch<KeptMediaList>('/duplicates/kept'),
    enabled,
    refetchInterval: live ? LIVE_INTERVAL_MS : false,
    refetchOnWindowFocus: false,
  })
}

// Refaz só a comparação, com a tolerância de agora e os hashes que já estão no cache.
export function useSearchDuplicates() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => apiFetch<JobInfo>('/duplicates/search', { method: 'POST' }),
    onSuccess: () => invalidateAfter(queryClient, 'duplicateGroups'),
  })
}

export function useChangeReference() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ key, ...request }: ChangeReferenceRequest & { key: string }) =>
      apiFetch<void>(`/duplicates/groups/${encodeURIComponent(key)}/reference`, {
        method: 'POST',
        body: JSON.stringify(request),
      }),
    onSuccess: () => invalidateAfter(queryClient, 'duplicateGroups'),
  })
}

// Decide manter as cópias: elas deixam o grupo e seguem o fluxo comum.
export function useKeepDuplicates() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (request: ItemIdsRequest) =>
      apiFetch<void>('/duplicates/keep', { method: 'POST', body: JSON.stringify(request) }),
    onSuccess: () => invalidateAfter(queryClient, 'duplicateGroups'),
  })
}

// Apaga a decisão de manter e devolve a mídia ao grupo na mesma resposta.
export function useRestoreDuplicates() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (request: ItemIdsRequest) =>
      apiFetch<void>('/duplicates/restore', { method: 'POST', body: JSON.stringify(request) }),
    onSuccess: () => invalidateAfter(queryClient, 'duplicateGroups'),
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
    onSuccess: () => invalidateAfter(queryClient, 'moveFiles'),
    onError: (error) => {
      const preview = changedPreview(error)
      if (preview) queryClient.setQueryData(PREVIEW_KEY, preview)
    },
  })
}

export function isPreviewChanged(error: Error | null): boolean {
  return error !== null && changedPreview(error) !== null
}
