import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { apiFetch } from './client'
import type { components } from './schema'

export type ReviewSummary = components['schemas']['ReviewSummary']
export type ReviewGroups = components['schemas']['ReviewGroups']
export type ReviewGroup = ReviewGroups['groups'][number]
export type ReviewPhotoPage = components['schemas']['ReviewPhotoPage']
export type ReviewPhoto = ReviewPhotoPage['items'][number]
export type ReviewTarget = components['schemas']['ReviewTarget']
export type ReviewFilter = ReviewTarget['filter']
export type ReviewActionResult = components['schemas']['ReviewActionResult']
export type ChangeTagsRequest = components['schemas']['ChangeTagsRequest']
export type TagMode = ChangeTagsRequest['mode']
export type ReviewTagsResult = components['schemas']['ReviewTagsResult']
export type ReviewPhotoDraft = ReviewTagsResult['previous'][number]
export type PresentTag = components['schemas']['PresentTag']
export type SuggestedTags = components['schemas']['SuggestedTags']
export type SuggestedTag = SuggestedTags['shared'][number]
export type SuggestionDecision = components['schemas']['SuggestedTagDecisionRequest']['decision']

const PAGE_SIZE = 60

export function useReviewSummary() {
  return useQuery({
    queryKey: ['review', 'summary'],
    queryFn: () => apiFetch<ReviewSummary>('/review/summary'),
  })
}

// Com `attentionOnly`, só os grupos que a classificação marcou como "precisa de atenção".
export function useReviewGroups(filter: ReviewFilter, attentionOnly: boolean) {
  return useQuery({
    queryKey: ['review', 'groups', filter, attentionOnly],
    queryFn: () =>
      apiFetch<ReviewGroups>(`/review/groups?filter=${filter}&attention_only=${attentionOnly}`),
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
function useReviewMutation<Variables, Result>(
  mutationFn: (variables: Variables) => Promise<Result>,
) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['review'] }),
  })
}

export type ReviewAction = 'approve' | 'reject' | 'revert'

export function useReviewAction() {
  return useReviewMutation(
    ({
      action,
      target,
      newTagName,
    }: {
      action: ReviewAction
      target: ReviewTarget
      // O nome da filha da tag nova: a aprovação o exige quando há mídia a revisar num grupo novo.
      newTagName?: string
    }) =>
      apiFetch<ReviewActionResult>(`/review/${action}`, {
        method: 'POST',
        body: JSON.stringify({ target, new_tag_name: newTagName }),
      }),
  )
}

export function useChangeReviewTags() {
  return useReviewMutation((request: ChangeTagsRequest) =>
    apiFetch<ReviewTagsResult>('/review/tags', { method: 'POST', body: JSON.stringify(request) }),
  )
}

// Troca a tag que o modelo deu ao grupo por uma das alternativas dele.
export function useSwapGroupTag() {
  return useReviewMutation(({ target, tag }: { target: ReviewTarget; tag: string }) =>
    apiFetch<ReviewTagsResult>('/review/group-tag', {
      method: 'POST',
      body: JSON.stringify({ target, tag }),
    }),
  )
}

// Devolve as fotos ao rascunho e ao estado que a última troca de tags guardou.
export function useRestoreReviewTags() {
  return useReviewMutation((previous: ReviewPhotoDraft[]) =>
    apiFetch<ReviewActionResult>('/review/tags/restore', {
      method: 'POST',
      body: JSON.stringify({ previous }),
    }),
  )
}

// As tags que as fotos escolhidas levam agora, com quantas fotos têm cada uma.
export function usePresentReviewTags(target: ReviewTarget, enabled: boolean) {
  return useQuery({
    queryKey: ['review', 'present-tags', target],
    queryFn: () =>
      apiFetch<PresentTag[]>('/review/tags/present', {
        method: 'POST',
        body: JSON.stringify({ target }),
      }),
    enabled,
    // A lista nasce da seleção de agora: cada abertura do diálogo lê de novo.
    gcTime: 0,
  })
}

// As tags ideais que o digiKam não tem: as pedidas por 2 ou mais grupos (`shared`) e por um só.
export function useSuggestedTags() {
  return useQuery({
    queryKey: ['review', 'suggested-tags'],
    queryFn: () => apiFetch<SuggestedTags>('/review/suggested-tags'),
  })
}

// Cria e aplica, renomeia ou recusa a tag sugerida, por todos os grupos que a pediram.
export function useDecideSuggestedTag() {
  return useReviewMutation(
    ({
      key,
      decision,
      newName,
    }: {
      key: string
      decision: SuggestionDecision
      // O caminho novo, em `rename`.
      newName?: string
    }) =>
      apiFetch<ReviewActionResult>('/review/suggested-tags/decide', {
        method: 'POST',
        body: JSON.stringify({ key, decision, new_name: newName }),
      }),
  )
}
