export class ApiError extends Error {
  status: number
  // O corpo JSON da resposta de erro: a 409 de uma prévia que mudou traz a prévia nova nele.
  body: unknown

  constructor(status: number, message: string, body?: unknown) {
    super(message)
    this.status = status
    this.body = body
  }
}

async function readError(response: Response): Promise<ApiError> {
  let body: unknown
  try {
    body = await response.json()
  } catch {
    // Corpo sem JSON: vale a mensagem genérica abaixo.
  }
  const detail = typeof body === 'object' && body !== null && 'detail' in body ? body.detail : null
  const message =
    typeof detail === 'string' ? detail : `O servidor respondeu com erro ${response.status}.`
  return new ApiError(response.status, message, body)
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, {
    ...init,
    // O FormData define o próprio Content-Type, com o limite das partes.
    headers: typeof init?.body === 'string' ? { 'Content-Type': 'application/json' } : undefined,
  })
  if (!response.ok) throw await readError(response)
  // A resposta 204 não tem corpo: quem a chama espera `void`.
  if (response.status === 204) return undefined as T
  return response.json()
}
