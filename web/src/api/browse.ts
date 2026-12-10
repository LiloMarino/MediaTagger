import { keepPreviousData, useQuery } from '@tanstack/react-query'

import type { components, operations } from '@/api/schema'

import { apiFetch } from './client'

export type BrowseListing = components['schemas']['BrowseListing']
type BrowseQuery = NonNullable<operations['browse_path']['parameters']['query']>
export type BrowseKind = NonNullable<BrowseQuery['kind']>

export function useBrowse(path: string, kind: BrowseKind, extension?: string) {
  const query = new URLSearchParams({ path, kind })
  if (extension) query.set('extension', extension)
  return useQuery({
    queryKey: ['browse', path, kind, extension],
    queryFn: () => apiFetch<BrowseListing>(`/browse?${query}`),
    placeholderData: keepPreviousData,
    retry: false,
  })
}
