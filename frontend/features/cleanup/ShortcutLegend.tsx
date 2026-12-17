import { ShortcutList } from '@/shared/components/ShortcutList'

const SHORTCUTS = [
  { keys: ['←', '↑', '↓', '→'], action: 'mover' },
  { keys: ['Shift'], action: 'com setas ou clique, selecionar várias' },
  { keys: ['Ctrl'], action: 'com clique, juntar ou tirar uma' },
  { keys: ['Ctrl', 'A'], action: 'selecionar a aba' },
  { keys: ['X'], action: 'descartar' },
  { keys: ['P'], action: 'manter' },
  { keys: ['U'], action: 'sem decisão' },
  { keys: ['Espaço'], action: 'abrir a lupa' },
]

// Os atalhos da Limpeza, numa linha discreta sob a barra de ações.
export function ShortcutLegend() {
  return <ShortcutList shortcuts={SHORTCUTS} />
}
