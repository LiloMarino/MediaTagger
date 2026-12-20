import { ShortcutList } from '@/shared/components/ShortcutList'

const SHORTCUTS = [
  { keys: ['←', '↑', '↓', '→'], action: 'mover' },
  { keys: ['Shift'], action: 'com setas ou clique, selecionar vários' },
  { keys: ['Ctrl', 'A'], action: 'selecionar todos' },
  { keys: ['Enter'], action: 'aceitar' },
  { keys: ['1', '2', '3'], action: 'trocar pela alternativa' },
  { keys: ['S'], action: 'sem tag' },
  { keys: ['Espaço'], action: 'abrir o grupo' },
  { keys: ['Ctrl', 'Z'], action: 'desfazer' },
]

// Os atalhos da Revisão, numa linha discreta sob as abas.
export function ReviewShortcutLegend() {
  return <ShortcutList shortcuts={SHORTCUTS} />
}
