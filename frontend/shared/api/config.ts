import { useQuery } from '@tanstack/react-query'

import { apiFetch } from './client'
import type { components } from './schema'

export type AppConfig = components['schemas']['AppConfig']
export type ConfigResponse = components['schemas']['ConfigResponse']
export type ConfigPatchRejected = components['schemas']['ConfigPatchRejected']

// Toda chave que o PATCH aceita, no formato `secao.campo` (`duplicates.phash_limit`).
export type ConfigKey = {
  [Section in keyof AppConfig]: `${Section}.${Extract<keyof AppConfig[Section], string>}`
}[keyof AppConfig]

// O tipo do valor de uma chave, tirado do contrato da API.
export type ConfigValue<Key extends ConfigKey> = Key extends `${infer Section}.${infer Field}`
  ? Section extends keyof AppConfig
    ? Field extends keyof AppConfig[Section]
      ? AppConfig[Section][Field]
      : never
    : never
  : never

export type ModelsResponse = components['schemas']['ModelsResponse']
export type ModelInUse = components['schemas']['ResolvedModel']

export const MODEL_SOURCE_LABELS: Record<ModelInUse['source'], string> = {
  loaded: 'carregado no servidor',
  pinned: 'fixado na configuração',
}

export function useConfig() {
  return useQuery({
    queryKey: ['config'],
    queryFn: () => apiFetch<ConfigResponse>('/config'),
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

// O modelo que a próxima chamada usa: o fixado na configuração ou o carregado no servidor.
export function useModelInUse() {
  return useQuery({
    queryKey: ['model-in-use'],
    queryFn: () => apiFetch<ModelInUse>('/model'),
    retry: false,
  })
}
