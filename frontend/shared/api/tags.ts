import { useQuery } from '@tanstack/react-query'

import { apiFetch } from './client'
import type { components } from './schema'

export type AppTag = components['schemas']['AppTagInfo']
export type AppTagList = components['schemas']['TagList']

export const APP_TAGS_KEY = ['tags']

// A lista de tags que o app cuida no modo sem o digiKam; com ele, o servidor responde 400.
export function useAppTags(enabled: boolean) {
  return useQuery({
    queryKey: APP_TAGS_KEY,
    queryFn: () => apiFetch<AppTagList>('/tags'),
    enabled,
    retry: false,
  })
}
