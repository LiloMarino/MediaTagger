import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import type { components } from '@/api/schema'

import { ApiError, apiFetch } from './client'
import type { JobInfo } from './jobs'

export type JournalRunInfo = components['schemas']['JournalRunInfo']
export type JournalRunReport = components['schemas']['JournalRunReport']
export type OperationInfo = components['schemas']['OperationInfo']
export type UndoPreview = components['schemas']['UndoPreview']
type UndoPreviewChanged = components['schemas']['UndoPreviewChanged']

// Com uma execução rodando a lista é consultada a cada segundo.
export function useRuns() {
  return useQuery({
    queryKey: ['history', 'runs'],
    queryFn: () => apiFetch<JournalRunInfo[]>('/history/runs'),
    refetchInterval: (query) => (query.state.data?.some((run) => run.status === 'running') ? 1000 : false),
  })
}

export function useRunReport(runId: number) {
  return useQuery({
    queryKey: ['history', 'report', runId],
    queryFn: () => apiFetch<JournalRunReport>(`/history/runs/${runId}/report`),
  })
}

// A prévia do desfazer lê o disco de agora: não é guardada entre aberturas do diálogo.
export function useUndoPreview(runId: number) {
  return useQuery({
    queryKey: ['history', 'undo-preview', runId],
    queryFn: () => apiFetch<UndoPreview>(`/history/runs/${runId}/undo/preview`, { method: 'POST' }),
    gcTime: 0,
    refetchOnWindowFocus: false,
    retry: false,
  })
}

function changedPreview(error: Error): UndoPreview | null {
  if (!(error instanceof ApiError) || error.status !== 409) return null
  const body = error.body as Partial<UndoPreviewChanged> | undefined
  return body?.preview ?? null
}

export function isUndoPreviewChanged(error: Error | null): boolean {
  return error !== null && changedPreview(error) !== null
}

export function useUndoRun(runId: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (fingerprint: UndoPreview['fingerprint']) =>
      apiFetch<JobInfo>(`/history/runs/${runId}/undo`, {
        method: 'POST',
        body: JSON.stringify({ fingerprint }),
      }),
    onSuccess: () =>
      Promise.all(
        ['history', 'inventory', 'duplicates', 'jobs'].map((key) =>
          queryClient.invalidateQueries({ queryKey: [key] }),
        ),
      ),
    onError: (error) => {
      const preview = changedPreview(error)
      if (preview) {
        queryClient.setQueryData(['history', 'undo-preview', runId], preview)
      }
    },
  })
}
