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

// A checagem rápida decide a tela de abertura: é o diagnóstico sem a prova da imagem no modelo,
// que pode levar até 120 s e só roda na tela Diagnóstico.
export function useQuickDiagnostics(enabled: boolean) {
  return useQuery({
    queryKey: ['diagnostics', 'quick'],
    queryFn: () => apiFetch<DiagnosticsReport>('/diagnostics/quick'),
    enabled,
    gcTime: 0,
  })
}
