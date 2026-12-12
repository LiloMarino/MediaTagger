import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { apiFetch } from '@/shared/api/client'
import type { components } from '@/shared/api/schema'

export type RunInfo = components['schemas']['RunInfo']
export type RunReport = components['schemas']['RunReport']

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

function useInvalidateAfterJobStart() {
  const queryClient = useQueryClient()
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: ['evaluation'] }),
      queryClient.invalidateQueries({ queryKey: ['jobs'] }),
    ])
}

export function useStartRun() {
  const onSuccess = useInvalidateAfterJobStart()
  return useMutation({
    mutationFn: (sampleSize: number) =>
      apiFetch<RunInfo>('/evaluation/runs', {
        method: 'POST',
        body: JSON.stringify({ sample_size: sampleSize }),
      }),
    onSuccess,
  })
}

export function useResumeRun() {
  const onSuccess = useInvalidateAfterJobStart()
  return useMutation({
    mutationFn: (runId: number) =>
      apiFetch<RunInfo>(`/evaluation/runs/${runId}/resume`, { method: 'POST' }),
    onSuccess,
  })
}
