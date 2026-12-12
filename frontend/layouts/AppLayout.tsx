import { NavLink, Outlet } from 'react-router'

import { buttonVariants } from '@/shared/components/ui/button'
import { cn } from '@/shared/lib/utils'

const SCREENS = [
  { to: '/', label: 'Início', end: true },
  { to: '/inventory', label: 'Entrada' },
  { to: '/duplicates', label: 'Duplicatas' },
  { to: '/classification', label: 'Classificação' },
  { to: '/review', label: 'Revisão' },
  { to: '/apply', label: 'Aplicar' },
  { to: '/history', label: 'Histórico' },
  { to: '/config', label: 'Configuração' },
  { to: '/diagnostics', label: 'Diagnóstico' },
  { to: '/test', label: 'Testar' },
  { to: '/evaluation', label: 'Avaliação' },
]

// A Lixeira fecha o menu, separada das etapas do fluxo.
const FOOTER_SCREEN = { to: '/trash', label: 'Lixeira' }

type ScreenLinkProps = {
  screen: { to: string; label: string; end?: boolean }
  className?: string
}

function ScreenLink({ screen, className }: ScreenLinkProps) {
  return (
    <NavLink
      to={screen.to}
      end={screen.end}
      className={({ isActive }) =>
        cn(buttonVariants({ variant: isActive ? 'secondary' : 'ghost' }), className)
      }
    >
      {screen.label}
    </NavLink>
  )
}

export function AppLayout() {
  return (
    <div className="min-h-screen bg-background text-foreground">
      {/* Menu das telas */}
      <header className="border-b">
        <nav className="mx-auto flex max-w-4xl items-center gap-1 px-4 py-2">
          <span className="mr-4 font-heading text-base font-semibold">MediaTagger</span>
          {SCREENS.map((screen) => (
            <ScreenLink key={screen.to} screen={screen} />
          ))}
          <ScreenLink screen={FOOTER_SCREEN} className="ml-auto" />
        </nav>
      </header>
      {/* Tela atual */}
      <main className="mx-auto max-w-4xl px-4 py-6">
        <Outlet />
      </main>
    </div>
  )
}
