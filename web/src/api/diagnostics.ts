import { useQuery } from '@tanstack/react-query'

import type { components } from '@/api/schema'

import { apiFetch } from './client'

export type DiagnosticsReport = components['schemas']['DiagnosticsReport']

// A prova do modelo é cara: o relatório só roda de novo pelo botão ou depois de salvar a configuração.
export function useDiagnostics() {
  return useQuery({
    queryKey: ['diagnostics'],
    queryFn: () => apiFetch<DiagnosticsReport>('/diagnostics'),
    staleTime: Infinity,
  })
}
