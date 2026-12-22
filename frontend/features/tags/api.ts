import { useMutation, useQueryClient } from '@tanstack/react-query'

import { apiFetch } from '@/shared/api/client'
import type { components } from '@/shared/api/schema'
import { APP_TAGS_KEY, type AppTagList } from '@/shared/api/tags'

type DeleteTagResult = components['schemas']['DeleteTagResult']

// A lista nova volta na resposta; o resto do app que lê as tags é lido de novo.
function useTagMutation<Variables, Result extends AppTagList>(
  mutationFn: (variables: Variables) => Promise<Result>,
) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: (result) => {
      queryClient.setQueryData(APP_TAGS_KEY, { tags: result.tags })
      void queryClient.invalidateQueries({ queryKey: ['library'] })
      void queryClient.invalidateQueries({ queryKey: ['review'] })
      void queryClient.invalidateQueries({ queryKey: ['classification', 'events-branch'] })
    },
  })
}

export function useCreateTag() {
  return useTagMutation((path: string) =>
    apiFetch<AppTagList>('/tags', { method: 'POST', body: JSON.stringify({ path }) }),
  )
}

export function useRenameTag() {
  return useTagMutation(({ path, newPath }: { path: string; newPath: string }) =>
    apiFetch<AppTagList>('/tags/rename', {
      method: 'POST',
      body: JSON.stringify({ path, new_path: newPath }),
    }),
  )
}

export function useDeleteTag() {
  return useTagMutation((path: string) =>
    apiFetch<DeleteTagResult>('/tags/delete', { method: 'POST', body: JSON.stringify({ path }) }),
  )
}
