import { type QueryClient, useQuery } from '@tanstack/react-query'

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

// `digikam`: o digiKam cuida das tags e o app só sugere. `folders`: sem o digiKam, o app cuida da
// lista de tags e organiza a Biblioteca por pastas.
export type LibraryMode = AppConfig['library']['mode']

// O modo tem de onde ler as tags: o banco do digiKam, ou a Biblioteca sem ele.
export function catalogConfigured(config: AppConfig) {
  return config.library.mode === 'digikam'
    ? config.digikam.database !== ''
    : config.paths.library !== ''
}

// O que falta para o modo ter de onde ler as tags, como o servidor diz.
export function missingCatalogMessage(config: AppConfig) {
  return config.library.mode === 'digikam'
    ? 'Escolha o banco do digiKam na Configuração: dele vem a lista de tags.'
    : 'Escolha a Biblioteca na Configuração: das fotos dela vem a lista de tags.'
}

// Onde as tags moram, para os textos: "na árvore do digiKam" ou "na lista de tags" do app.
export function inTagTree(mode: LibraryMode) {
  return mode === 'digikam' ? 'na árvore do digiKam' : 'na lista de tags'
}

// O modo da configuração já lida; com o digiKam enquanto ela não chega.
export function useLibraryMode(): LibraryMode {
  const { data } = useConfig()
  return data?.config.library.mode ?? 'digikam'
}

// O modo da última configuração salva, para quem acabou de gravar e ainda não renderizou de novo.
export function savedLibraryMode(queryClient: QueryClient): LibraryMode {
  const saved = queryClient.getQueryData<ConfigResponse>(['config'])
  return saved?.config.library.mode ?? 'digikam'
}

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
