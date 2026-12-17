import { Kbd } from '@/shared/components/ui/kbd'

type Shortcut = { keys: string[]; action: string }

// Os atalhos do teclado, numa linha discreta sob a barra de ações.
export function ShortcutList({ shortcuts }: { shortcuts: Shortcut[] }) {
  return (
    <ul className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-muted-foreground">
      {shortcuts.map((shortcut) => (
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
