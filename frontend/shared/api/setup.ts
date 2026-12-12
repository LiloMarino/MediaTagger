import { useQuery } from '@tanstack/react-query'

import { apiFetch } from './client'
import type { components } from './schema'

export type SetupStatus = components['schemas']['SetupStatus']
export type InboxCounts = components['schemas']['InboxCounts']

// A regra de quando o assistente abre mora no servidor; a leitura se refaz a cada gravação da
// configuração (ver `useConfigField`).
export function useSetup() {
  return useQuery({
    queryKey: ['setup'],
    queryFn: () => apiFetch<SetupStatus>('/setup'),
  })
}

// A contagem direta da pasta de entrada, sem gravar nada; nula quando a pasta não existe.
export function useInboxCounts() {
  return useQuery({
    queryKey: ['setup', 'inbox-counts'],
    queryFn: () => apiFetch<InboxCounts | null>('/setup/inbox-counts'),
    refetchOnMount: 'always',
  })
}
