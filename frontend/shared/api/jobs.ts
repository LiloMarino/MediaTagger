import { queryOptions, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'

import { apiFetch } from './client'
import type { components } from './schema'

export type JobInfo = components['schemas']['JobInfo']
export type JobsOverview = components['schemas']['JobsOverview']

// Enquanto há tarefa rodando ou na fila a tela consulta o servidor a cada segundo; sem nenhuma, a
// consulta para. O card da etapa e o painel de tarefas leem esta mesma consulta.
const jobsQuery = queryOptions({
  queryKey: ['jobs'],
  queryFn: () => apiFetch<JobsOverview>('/jobs'),
  refetchInterval: (query) => {
    const overview = query.state.data
    return overview && (overview.running || overview.queued.length > 0) ? 1000 : false
  },
})

export function useJobs() {
  return useQuery(jobsQuery)
}

// A tarefa que roda agora, ou null.
export function useCurrentJob() {
  return useQuery({ ...jobsQuery, select: (overview) => overview.running })
}

// A última tarefa de um dos tipos que terminou sem chegar a rodar (não havia o que fazer, ou a
// prévia deixou de valer): ela não tem registro no banco, e a tela da etapa mostra o motivo.
export function useUnstartedJob(kinds: JobInfo['kind'][]) {
  return useQuery({
    ...jobsQuery,
    select: (overview) => {
      const last = overview.recent.find((job) => kinds.includes(job.kind))
      return last && last.id === null ? last : null
    },
  })
}

// Quando a tarefa que roda muda (uma terminou, outra começou), os dados das etapas são lidos de
// novo: listas, contagens e cards refletem o que a tarefa gravou.
export function useRefreshOnJobChange() {
  const queryClient = useQueryClient()
  const { data: running } = useCurrentJob()
  const queueId = running?.queue_id ?? null

  useEffect(() => {
    void queryClient.invalidateQueries({ predicate: (query) => query.queryKey[0] !== 'jobs' })
  }, [queryClient, queueId])
}

export function useStopJob() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => apiFetch<JobInfo | null>('/jobs/stop', { method: 'POST' }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['jobs'] }),
  })
}

// Tira da fila uma tarefa que ainda não começou, pelo `queue_id`.
export function useRemoveQueuedJob() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (queueId: number) =>
      apiFetch<JobsOverview>(`/jobs/queue/${queueId}`, { method: 'DELETE' }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['jobs'] }),
  })
}
