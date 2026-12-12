import { useQuery } from '@tanstack/react-query'

import { apiFetch } from './client'
import { useCurrentJob } from './jobs'
import type { components } from './schema'

export type FlowCounts = components['schemas']['FlowCounts']

// As contagens da barra de cima: toda mutação as invalida (ver main.tsx) e, com um trabalho
// rodando, a leitura se repete a cada segundo.
export function useFlow() {
  const { data: job } = useCurrentJob()
  return useQuery({
    queryKey: ['flow'],
    queryFn: () => apiFetch<FlowCounts>('/flow'),
    refetchInterval: job ? 1000 : false,
  })
}
