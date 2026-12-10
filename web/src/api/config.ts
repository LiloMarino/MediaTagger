import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import type { components } from '@/api/schema'

import { apiFetch } from './client'

export type AppConfig = components['schemas']['AppConfig']
export type ConfigResponse = components['schemas']['ConfigResponse']
export type ModelsResponse = components['schemas']['ModelsResponse']

export function useConfig() {
  return useQuery({
    queryKey: ['config'],
    queryFn: () => apiFetch<ConfigResponse>('/config'),
  })
}

export function useSaveConfig() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (config: AppConfig) =>
      apiFetch<ConfigResponse>('/config', { method: 'PUT', body: JSON.stringify(config) }),
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: ['config'] }),
        queryClient.invalidateQueries({ queryKey: ['diagnostics'] }),
      ]),
  })
}

// Quem pede é o backend: o servidor do modelo é local, e o navegador não o alcança direto.
export function useModels(baseUrl: string) {
  return useQuery({
    queryKey: ['models', baseUrl],
    queryFn: () => apiFetch<ModelsResponse>(`/models?base_url=${encodeURIComponent(baseUrl)}`),
    enabled: baseUrl !== '',
  })
}
