import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import type { components } from '@/api/schema'

import { apiFetch } from './client'

export type ReviewSummary = components['schemas']['ReviewSummary']
export type ReviewGroups = components['schemas']['ReviewGroups']
export type ReviewGroup = ReviewGroups['groups'][number]
export type ReviewEvent = components['schemas']['ReviewEvent']
export type ReviewPhotoPage = components['schemas']['ReviewPhotoPage']
export type ReviewPhoto = ReviewPhotoPage['items'][number]
export type ReviewTarget = components['schemas']['ReviewTarget']
export type ReviewFilter = ReviewTarget['filter']
export type ReviewActionResult = components['schemas']['ReviewActionResult']
export type ChangeTagsRequest = components['schemas']['ChangeTagsRequest']
export type TagMode = ChangeTagsRequest['mode']
export type EventReviewRequest = components['schemas']['EventReviewRequest']

const PAGE_SIZE = 60

export function useReviewSummary() {
  return useQuery({
    queryKey: ['review', 'summary'],
    queryFn: () => apiFetch<ReviewSummary>('/review/summary'),
  })
}

export function useReviewGroups(filter: ReviewFilter) {
  return useQuery({
    queryKey: ['review', 'groups', filter],
    queryFn: () => apiFetch<ReviewGroups>(`/review/groups?filter=${filter}`),
  })
}

// As fotos de um grupo vêm por página: a próxima só é pedida quando a pessoa pede.
export function useReviewPhotos(group: string, filter: ReviewFilter, enabled: boolean) {
  return useInfiniteQuery({
    queryKey: ['review', 'photos', group, filter],
    queryFn: ({ pageParam }) =>
      apiFetch<ReviewPhotoPage>(
        `/review/photos?group=${encodeURIComponent(group)}&filter=${filter}&offset=${pageParam}&limit=${PAGE_SIZE}`,
      ),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => {
      const loaded = pages.reduce((sum, page) => sum + page.items.length, 0)
      return loaded < last.total ? loaded : undefined
    },
    enabled,
  })
}

// Toda ação da revisão muda o rascunho: as contagens, os grupos e as páginas são lidos de novo.
function useReviewMutation<Variables, Result>(mutationFn: (variables: Variables) => Promise<Result>) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['review'] }),
  })
}

export type ReviewAction = 'approve' | 'reject' | 'revert'

export function useReviewAction() {
  return useReviewMutation(({ action, target }: { action: ReviewAction; target: ReviewTarget }) =>
    apiFetch<ReviewActionResult>(`/review/${action}`, {
      method: 'POST',
      body: JSON.stringify({ target }),
    }),
  )
}

export function useChangeReviewTags() {
  return useReviewMutation((request: ChangeTagsRequest) =>
    apiFetch<ReviewActionResult>('/review/tags', { method: 'POST', body: JSON.stringify(request) }),
  )
}

export function useReviewEvent() {
  return useReviewMutation(
    ({ eventId, request }: { eventId: number; request: EventReviewRequest }) =>
      apiFetch<ReviewEvent>(`/review/events/${eventId}`, {
        method: 'POST',
        body: JSON.stringify(request),
      }),
  )
}
