import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { apiFetch } from './client'
import type { JobInfo } from './jobs'
import type { components } from './schema'

export type ClassificationSummary = components['schemas']['ClassificationSummary']
export type ClassificationFailure = components['schemas']['FailureInfo']
export type CalendarEntry = components['schemas']['CalendarEntry']
export type EventsBranchInfo = components['schemas']['EventsBranchInfo']
export type StartClassificationRequest = components['schemas']['StartClassificationRequest']

// Com um lote rodando a contagem é consultada a cada segundo; a última consulta já traz o estado
// final.
export function useClassificationSummary() {
  return useQuery({
    queryKey: ['classification', 'summary'],
    queryFn: () => apiFetch<ClassificationSummary>('/classification/summary'),
    refetchInterval: (query) => (query.state.data?.last_job?.status === 'running' ? 1000 : false),
  })
}

export function useClassificationFailures(running: boolean) {
  return useQuery({
    queryKey: ['classification', 'failures'],
    queryFn: () => apiFetch<ClassificationFailure[]>('/classification/failures'),
    refetchInterval: running ? 1000 : false,
  })
}

// O ramo de eventos lê o banco do digiKam: sem banco escolhido, a consulta nem sai.
export function useEventsBranch(enabled: boolean) {
  return useQuery({
    queryKey: ['classification', 'events-branch'],
    queryFn: () => apiFetch<EventsBranchInfo>('/classification/events-branch'),
    enabled,
  })
}

export function useStartClassification() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (request: StartClassificationRequest) =>
      apiFetch<JobInfo>('/classification/run', { method: 'POST', body: JSON.stringify(request) }),
    // O servidor guarda os limites usados na configuração: a tela os lê de volta.
    onSuccess: () =>
      Promise.all(
        ['classification', 'jobs', 'config'].map((key) =>
          queryClient.invalidateQueries({ queryKey: [key] }),
        ),
      ),
  })
}
