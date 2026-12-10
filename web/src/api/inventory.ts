import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import type { components } from '@/api/schema'

import { apiFetch } from './client'
import type { JobInfo } from './jobs'

export type InventorySummary = components['schemas']['InventorySummary']
export type InventoryItemInfo = components['schemas']['InventoryItemInfo']

// Com um inventário rodando a contagem é consultada a cada segundo; a última consulta já traz o
// estado final.
export function useInventorySummary() {
  return useQuery({
    queryKey: ['inventory', 'summary'],
    queryFn: () => apiFetch<InventorySummary>('/inventory/summary'),
    refetchInterval: (query) => (query.state.data?.running ? 1000 : false),
  })
}

export function useInventoryFailures(running: boolean) {
  return useQuery({
    queryKey: ['inventory', 'failures'],
    queryFn: () => apiFetch<InventoryItemInfo[]>('/inventory/failures'),
    refetchInterval: running ? 1000 : false,
  })
}

export function useStartInventory() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => apiFetch<JobInfo>('/inventory/run', { method: 'POST' }),
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: ['inventory'] }),
        queryClient.invalidateQueries({ queryKey: ['jobs'] }),
      ]),
  })
}
