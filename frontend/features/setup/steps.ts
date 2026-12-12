// Os cinco passos do assistente, na ordem; `path` é o trecho da rota sob `/setup`.
export const SETUP_STEPS = [
  { path: 'model', label: 'Modelo' },
  { path: 'digikam', label: 'digiKam' },
  { path: 'events', label: 'Eventos' },
  { path: 'folders', label: 'Pastas' },
  { path: 'first-media', label: 'Primeiras fotos' },
] as const

export type SetupStepPath = (typeof SETUP_STEPS)[number]['path']
