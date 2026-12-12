import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { apiFetch } from './client'
import type { components } from './schema'

export type JobInfo = components['schemas']['JobInfo']

// Enquanto há trabalho a tela consulta o servidor a cada segundo; sem trabalho, a consulta para.
export function useCurrentJob() {
  return useQuery({
    queryKey: ['jobs', 'current'],
    queryFn: () => apiFetch<JobInfo | null>('/jobs/current'),
    refetchInterval: (query) => (query.state.data ? 1000 : false),
  })
}

export function useStopJob() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => apiFetch<JobInfo | null>('/jobs/stop', { method: 'POST' }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['jobs'] }),
  })
}
