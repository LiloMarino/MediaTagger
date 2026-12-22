import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { apiFetch } from './client'
import type { components } from './schema'

export type ReviewSummary = components['schemas']['ReviewSummary']
export type ReviewGroups = components['schemas']['ReviewGroups']
export type ReviewGroup = ReviewGroups['groups'][number]
export type ReviewSituation = ReviewGroup['situation']
export type ReviewSituationCounts = ReviewGroups['counts']
export type ReviewPhotoPage = components['schemas']['ReviewPhotoPage']
export type ReviewPhoto = ReviewPhotoPage['items'][number]
export type ReviewTarget = components['schemas']['ReviewTarget']
export type ReviewFilter = ReviewTarget['filter']
export type ReviewActionResult = components['schemas']['ReviewActionResult']
export type ReviewDecision = components['schemas']['DecideRequest']['decision']
export type ChangeTagsRequest = components['schemas']['ChangeTagsRequest']
export type ReviewTagsResult = components['schemas']['ReviewTagsResult']
export type ReviewPhotoDraft = ReviewTagsResult['previous'][number]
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

// Os grupos de uma situação, com a contagem de grupos de cada situação.
export function useReviewGroups(situation: ReviewSituation) {
  return useQuery({
    queryKey: ['review', 'groups', situation],
    queryFn: () => apiFetch<ReviewGroups>(`/review/groups?situation=${situation}`),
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
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['review'] })
      // Sem o digiKam, a tag nova aprovada ou acrescentada entra na lista de tags.
      void queryClient.invalidateQueries({ queryKey: ['tags'] })
      return queryClient.invalidateQueries({ queryKey: ['library'] })
    },
  })
}

// Decide por um alvo: aceita as tags de agora, troca a tag do grupo por uma alternativa ou aprova
// sem tag.
export function useDecideGroup() {
  return useReviewMutation(
    ({
      target,
      decision,
      tag,
      newTagName,
    }: {
      target: ReviewTarget
      decision: ReviewDecision
      // A alternativa escolhida, em `alternative`.
      tag?: string
      // O nome da filha da tag nova ou o complemento do tipo, em `accept`.
      newTagName?: string
    }) =>
      apiFetch<ReviewActionResult>('/review/decide', {
        method: 'POST',
        body: JSON.stringify({ target, decision, tag, new_tag_name: newTagName }),
      }),
  )
}

// Devolve as mídias do alvo ao rascunho de antes de qualquer decisão.
export function useRevertGroup() {
  return useReviewMutation((target: ReviewTarget) =>
    apiFetch<ReviewActionResult>('/review/revert', {
      method: 'POST',
      body: JSON.stringify({ target }),
    }),
  )
}

// Aprova sem tag as mídias a revisar dos grupos que o modelo não resolveu.
export function useLeaveUntagged() {
  return useReviewMutation(() =>
    apiFetch<components['schemas']['UntaggedResult']>('/review/leave-untagged', { method: 'POST' }),
  )
}

export type TagAction = ChangeTagsRequest['mode']

// Troca as tags das mídias do alvo pelas escolhidas; sem o digiKam, também acrescenta ou tira.
export function useChangeReviewTags() {
  return useReviewMutation(
    ({
      target,
      tags,
      mode = 'replace',
    }: Pick<ChangeTagsRequest, 'target' | 'tags'> & {
      mode?: TagAction
    }) =>
      apiFetch<ReviewTagsResult>('/review/tags', {
        method: 'POST',
        body: JSON.stringify({ target, mode, tags }),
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
