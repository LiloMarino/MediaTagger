import { Kbd } from '@/shared/components/ui/kbd'

const SHORTCUTS: { keys: string[]; action: string }[] = [
  { keys: ['←', '↑', '↓', '→'], action: 'mover' },
  { keys: ['Shift'], action: 'com setas ou clique, selecionar várias' },
  { keys: ['Ctrl'], action: 'com clique, juntar ou tirar uma' },
  { keys: ['Ctrl', 'A'], action: 'selecionar a aba' },
  { keys: ['X'], action: 'descartar' },
  { keys: ['P'], action: 'manter' },
  { keys: ['U'], action: 'sem decisão' },
  { keys: ['Espaço'], action: 'abrir a lupa' },
]

// Os atalhos do teclado, numa linha discreta sob a barra de ações.
export function ShortcutLegend() {
  return (
    <ul className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-muted-foreground">
      {SHORTCUTS.map((shortcut) => (
        <li key={shortcut.action} className="flex items-center gap-1.5">
          <span className="flex gap-0.5">
            {shortcut.keys.map((key) => (
              <Kbd key={key}>{key}</Kbd>
            ))}
          </span>
          {shortcut.action}
        </li>
      ))}
    </ul>
  )
}
