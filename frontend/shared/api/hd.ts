import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { apiFetch } from './client'
import type { JobInfo } from './jobs'
import type { components } from './schema'

export type HdCategoryTotal = components['schemas']['HdCategoryTotal']
export type HdCategory = HdCategoryTotal['category']
export type HdExtensionTotal = components['schemas']['HdExtensionTotal']
export type HdSummary = components['schemas']['HdSummary']
export type HdFailure = components['schemas']['HdFailure']
export type HdFailures = components['schemas']['HdFailures']

// Com um inventário do HD rodando o relatório é consultado a cada segundo; a última consulta já
// traz o estado final.
export function useHdSummary() {
  return useQuery({
    queryKey: ['hd', 'summary'],
    queryFn: () => apiFetch<HdSummary>('/hd/summary'),
    refetchInterval: (query) => (query.state.data?.running ? 1000 : false),
  })
}

export function useHdFailures(running: boolean) {
  return useQuery({
    queryKey: ['hd', 'failures'],
    queryFn: () => apiFetch<HdFailures>('/hd/failures'),
    refetchInterval: running ? 1000 : false,
  })
}

export function useStartHdInventory() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => apiFetch<JobInfo>('/hd/run', { method: 'POST' }),
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: ['hd'] }),
        queryClient.invalidateQueries({ queryKey: ['jobs'] }),
      ]),
  })
}
