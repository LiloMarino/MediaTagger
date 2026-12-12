import { useMutation } from '@tanstack/react-query'

import { apiFetch } from '@/shared/api/client'
import type { components } from '@/shared/api/schema'

export type ClassifyTestResponse = components['schemas']['ClassifyTestResponse']

// O arquivo vai por multipart: o backend o lê em memória, sem gravar a foto.
export function useClassifyTestPhoto() {
  return useMutation({
    mutationFn: (file: File) => {
      const body = new FormData()
      body.append('file', file)
      return apiFetch<ClassifyTestResponse>('/classify/test', { method: 'POST', body })
    },
  })
}
