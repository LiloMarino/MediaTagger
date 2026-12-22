import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'

import { apiFetch } from './client'
import type { ConfigKey, ConfigResponse, ConfigValue } from './config'

// Texto grava ao parar de digitar; seletor, número e caixa gravam na hora.
export const TEXT_SAVE_DELAY_MS = 600
const SAVED_MARK_MS = 2000

export type ConfigFieldStatus = 'idle' | 'saving' | 'saved' | 'error'

// Como o campo mostra o valor (o rascunho) e o que ele manda ao servidor.
export type ConfigCodec<Draft, Value> = {
  toDraft: (saved: Value) => Draft
  toValue: (draft: Draft) => unknown
  // A mensagem do rascunho que nem chega ao servidor; vazio quando a regra é só do servidor.
  validate?: (draft: Draft) => string | null
}

export type ConfigField<Draft> = {
  draft: Draft
  // O valor que o servidor recebe para o rascunho de agora.
  value: unknown
  status: ConfigFieldStatus
  error: string | null
  change: (draft: Draft, options?: { delay?: number }) => void
  // Grava o que espera a pausa da digitação; devolve se o campo ficou salvo sem erro.
  flush: () => Promise<boolean>
}

export const textCodec: ConfigCodec<string, string> = {
  toDraft: (saved) => saved,
  toValue: (draft) => draft.trim(),
}

// Texto opcional: o campo vazio grava nulo.
export const optionalTextCodec: ConfigCodec<string, string | null> = {
  toDraft: (saved) => saved ?? '',
  toValue: (draft) => (draft.trim() === '' ? null : draft.trim()),
}

// Número opcional ou obrigatório: o campo vazio vira nulo, e o servidor recusa onde nulo não vale.
export const numberCodec: ConfigCodec<number | null, number | null> = {
  toDraft: (saved) => saved,
  toValue: (draft) => draft,
}

const identityCodec: ConfigCodec<unknown, unknown> = {
  toDraft: (saved) => saved,
  toValue: (draft) => draft,
}

type SentDraft<Draft> = { draft: Draft }

// A regra de salvar a configuração mora aqui: cada campo grava a própria chave por PATCH, o
// servidor valida a configuração inteira e a tela mostra "Salvo" ou o erro ao lado do campo.
// `saved` chega já resolvido pelo pai; o rascunho só existe depois que a pessoa mexe no campo.
export function useConfigField<Key extends ConfigKey>(
  key: Key,
  saved: ConfigValue<Key>,
): ConfigField<ConfigValue<Key>>
export function useConfigField<Key extends ConfigKey, Draft>(
  key: Key,
  saved: ConfigValue<Key>,
  codec: ConfigCodec<Draft, ConfigValue<Key>>,
): ConfigField<Draft>
export function useConfigField<Key extends ConfigKey>(
  key: Key,
  saved: ConfigValue<Key>,
  codec: ConfigCodec<unknown, unknown> = identityCodec,
): ConfigField<unknown> {
  const queryClient = useQueryClient()
  const [edited, setEdited] = useState<SentDraft<unknown> | null>(null)
  const [status, setStatus] = useState<ConfigFieldStatus>('idle')
  const [error, setError] = useState<string | null>(null)

  // O pedido mais recente é o dono do campo: a resposta de um pedido velho não muda nada.
  const latestRequest = useRef(0)
  const lastSave = useRef<Promise<boolean>>(Promise.resolve(true))
  const waiting = useRef<SentDraft<unknown> | null>(null)
  const pauseTimer = useRef<ReturnType<typeof setTimeout>>(undefined)
  const savedMarkTimer = useRef<ReturnType<typeof setTimeout>>(undefined)

  const draft = edited ? edited.draft : codec.toDraft(saved)

  async function request(next: unknown): Promise<boolean> {
    const message = codec.validate?.(next) ?? null
    const id = ++latestRequest.current
    clearTimeout(savedMarkTimer.current)
    if (message) {
      setStatus('error')
      setError(message)
      return false
    }
    setStatus('saving')
    setError(null)
    try {
      const response = await apiFetch<ConfigResponse>('/config', {
        method: 'PATCH',
        body: JSON.stringify({ key, value: codec.toValue(next) }),
      })
      if (id !== latestRequest.current) return true
      queryClient.setQueryData(['config'], response)
      // O modo muda de onde vêm as tags, as etapas e as conferências: tudo é lido de novo.
      if (key === 'library.mode') {
        void queryClient.invalidateQueries({ predicate: (query) => query.queryKey[0] !== 'config' })
        setStatus('saved')
        savedMarkTimer.current = setTimeout(() => setStatus('idle'), SAVED_MARK_MS)
        return true
      }
      void queryClient.invalidateQueries({ queryKey: ['diagnostics'] })
      void queryClient.invalidateQueries({ queryKey: ['setup'] })
      if (key.startsWith('model.'))
        void queryClient.invalidateQueries({ queryKey: ['model-in-use'] })
      // O relatório do HD conta só o que está dentro da pasta do HD de agora.
      if (key.startsWith('hd.')) void queryClient.invalidateQueries({ queryKey: ['hd'] })
      // O ramo de eventos deduzido sai do banco do digiKam e da escolha salva.
      if (key === 'classification.events_branch' || key === 'digikam.database')
        void queryClient.invalidateQueries({ queryKey: ['classification', 'events-branch'] })
      setStatus('saved')
      savedMarkTimer.current = setTimeout(() => setStatus('idle'), SAVED_MARK_MS)
      return true
    } catch (failure) {
      if (id !== latestRequest.current) return false
      setStatus('error')
      setError(failure instanceof Error ? failure.message : 'Não foi possível salvar.')
      return false
    }
  }

  function change(next: unknown, options: { delay?: number } = {}) {
    setEdited({ draft: next })
    clearTimeout(pauseTimer.current)
    if (!options.delay) {
      waiting.current = null
      lastSave.current = request(next)
      return
    }
    waiting.current = { draft: next }
    pauseTimer.current = setTimeout(() => {
      waiting.current = null
      lastSave.current = request(next)
    }, options.delay)
  }

  function flush(): Promise<boolean> {
    clearTimeout(pauseTimer.current)
    const pending = waiting.current
    if (pending) {
      waiting.current = null
      lastSave.current = request(pending.draft)
    }
    return lastSave.current
  }

  // Sair da tela com a digitação esperando a pausa grava o que ficou.
  // O corpo só toca refs e o que é fixo na vida do campo (chave, codec, cliente): roda uma vez.
  useEffect(
    () => () => {
      clearTimeout(savedMarkTimer.current)
      void flush()
    },
    // oxlint-disable-next-line react-hooks/exhaustive-deps
    [],
  )

  return { draft, value: codec.toValue(draft), status, error, change, flush }
}
