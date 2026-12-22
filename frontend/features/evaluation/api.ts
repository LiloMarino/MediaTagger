import { useMutation, useQuery } from '@tanstack/react-query'

import { apiFetch } from '@/shared/api/client'
import { useInvalidateAfterJobStart } from '@/shared/api/evaluation'
import type { components } from '@/shared/api/schema'

export type RunInfo = components['schemas']['RunInfo']
export type RunReport = components['schemas']['RunReport']
export type StartRunRequest = components['schemas']['StartRunRequest']

// Uma rodada em andamento é consultada a cada segundo; a última consulta já traz o estado final.
function isRunning(runs: RunInfo[] | undefined) {
  return runs?.some((run) => run.status === 'running') ?? false
}

export function useRuns() {
  return useQuery({
    queryKey: ['evaluation', 'runs'],
    queryFn: () => apiFetch<RunInfo[]>('/evaluation/runs'),
    refetchInterval: (query) => (isRunning(query.state.data) ? 1000 : false),
  })
}

export function useRunReport(runId: number) {
  return useQuery({
    queryKey: ['evaluation', 'report', runId],
    queryFn: () => apiFetch<RunReport>(`/evaluation/runs/${runId}`),
    refetchInterval: (query) => (query.state.data?.run.status === 'running' ? 1000 : false),
  })
}

export function useStartRun() {
  const onSuccess = useInvalidateAfterJobStart()
  return useMutation({
    mutationFn: (request: StartRunRequest) =>
      apiFetch<RunInfo>('/evaluation/runs', { method: 'POST', body: JSON.stringify(request) }),
    onSuccess,
  })
}

export type EvaluationReadiness = components['schemas']['EvaluationReadiness']

// Sem o digiKam, a medição espera a Biblioteca ter fotos rotuladas; com ele, está sempre pronta.
export function useEvaluationReadiness() {
  return useQuery({
    queryKey: ['evaluation', 'readiness'],
    queryFn: () => apiFetch<EvaluationReadiness>('/evaluation/readiness'),
    retry: false,
  })
}

export type GroupingCutoffs = components['schemas']['GroupingCutoffs']

export function useGroupingCutoffs() {
  return useQuery({
    queryKey: ['evaluation', 'grouping-cutoffs'],
    queryFn: () => apiFetch<GroupingCutoffs>('/evaluation/grouping-cutoffs'),
  })
}

export type DiscoveryOverview = components['schemas']['DiscoveryOverview']
export type DiscoveryExport = components['schemas']['DiscoveryExport']
export type DiscoveryRunInfo = components['schemas']['DiscoveryRunInfo']
export type DiscoveryReport = components['schemas']['DiscoveryReport']
export type DiscoveryCombination = components['schemas']['DiscoveryCombination']
export type StartDiscoveryRequest = components['schemas']['StartDiscoveryRequest']

// Quantos grupos o exportar levaria e os modelos de embedding sugeridos.
export function useDiscoveryOverview() {
  return useQuery({
    queryKey: ['evaluation', 'discovery', 'overview'],
    queryFn: () => apiFetch<DiscoveryOverview>('/evaluation/discovery'),
    retry: false,
  })
}

export function useExportDiscovery() {
  return useMutation({
    mutationFn: (folder: string) =>
      apiFetch<DiscoveryExport>('/evaluation/discovery/export', {
        method: 'POST',
        body: JSON.stringify({ folder }),
      }),
  })
}

export function useDiscoveryRuns() {
  return useQuery({
    queryKey: ['evaluation', 'discovery', 'runs'],
    queryFn: () => apiFetch<DiscoveryRunInfo[]>('/evaluation/discovery/runs'),
    refetchInterval: (query) =>
      query.state.data?.some((run) => run.status === 'running') ? 1000 : false,
  })
}

export function useDiscoveryReport(runId: number | null) {
  return useQuery({
    queryKey: ['evaluation', 'discovery', 'report', runId],
    queryFn: () => apiFetch<DiscoveryReport>(`/evaluation/discovery/runs/${runId}`),
    enabled: runId !== null,
    refetchInterval: (query) => (query.state.data?.run.status === 'running' ? 1000 : false),
  })
}

export function useStartDiscovery() {
  const onSuccess = useInvalidateAfterJobStart()
  return useMutation({
    mutationFn: (request: StartDiscoveryRequest) =>
      apiFetch<DiscoveryRunInfo>('/evaluation/discovery/runs', {
        method: 'POST',
        body: JSON.stringify(request),
      }),
    onSuccess,
  })
}
