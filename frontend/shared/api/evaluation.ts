import { useMutation, useQueryClient } from '@tanstack/react-query'

import { apiFetch } from './client'
import type { components } from './schema'

type RunInfo = components['schemas']['RunInfo']

// Quem põe uma tarefa na fila renova a lista de tarefas e os dados da etapa.
export function useInvalidateAfterJobStart() {
  const queryClient = useQueryClient()
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: ['evaluation'] }),
      queryClient.invalidateQueries({ queryKey: ['jobs'] }),
    ])
}

// A rodada retomada segue de onde parou; com outra tarefa rodando, entra na fila.
export function useResumeRun() {
  const onSuccess = useInvalidateAfterJobStart()
  return useMutation({
    mutationFn: (runId: number) =>
      apiFetch<RunInfo>(`/evaluation/runs/${runId}/resume`, { method: 'POST' }),
    onSuccess,
  })
}
