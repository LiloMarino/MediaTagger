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
