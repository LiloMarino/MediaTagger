import type { LibraryMode } from '@/shared/api/config'

// Os passos do assistente, na ordem; `path` é o trecho da rota sob `/setup`. O passo do banco do
// digiKam só existe no modo com ele; sem ele, as pastas vêm antes dos eventos, que são deduzidos das
// tags das fotos da Biblioteca.
const ALL_SETUP_STEPS = [
  { path: 'model', label: 'Modelo' },
  { path: 'mode', label: 'digiKam?' },
  { path: 'digikam', label: 'Banco' },
  { path: 'events', label: 'Eventos' },
  { path: 'folders', label: 'Pastas' },
  { path: 'first-media', label: 'Primeiras fotos' },
] as const

export type SetupStepPath = (typeof ALL_SETUP_STEPS)[number]['path']

const WITHOUT_DIGIKAM: SetupStepPath[] = ['model', 'mode', 'folders', 'events', 'first-media']

export function setupSteps(mode: LibraryMode) {
  if (mode === 'digikam') return [...ALL_SETUP_STEPS]
  return WITHOUT_DIGIKAM.map((path) => ALL_SETUP_STEPS.find((step) => step.path === path)!)
}
