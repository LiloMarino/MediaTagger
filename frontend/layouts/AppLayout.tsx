import { Navigate, Outlet, useLocation } from 'react-router'

import { useRefreshOnJobChange } from '@/shared/api/jobs'
import { useSetup } from '@/shared/api/setup'
import { Checking } from '@/shared/components/Checking'
import { Toaster } from '@/shared/components/ui/sonner'
import { cn } from '@/shared/lib/utils'

import { TopBar } from './TopBar'

// Toda tela do app exige a configuração completa: com `needed`, qualquer rota vai ao assistente.
// Um `needed` que veio do cache só vale depois de lido de novo (o fim do assistente deixa o
// cache com `needed` até a leitura nova chegar). O erro da leitura segue para a tela, e o
// `StartScreen` leva a raiz ao Diagnóstico.
function SetupGate() {
  const { data: setup, error, isFetching } = useSetup()

  if (error) return <Outlet />
  if (!setup || (setup.needed && isFetching)) return <Checking />
  if (setup.needed) return <Navigate to="/setup" replace />
  return <Outlet />
}

// As telas de foto julgam miniaturas lado a lado e ocupam a largura da janela; as outras ficam
// na coluna estreita.
const PHOTO_PATHS = ['/duplicates', '/cleanup', '/trash']

export function AppLayout() {
  useRefreshOnJobChange()
  const { pathname } = useLocation()

  return (
    <div className="min-h-screen bg-background text-foreground">
      {/* Barra de cima */}
      <TopBar />
      {/* Tela atual */}
      <main
        className={cn(
          'mx-auto px-4 py-6',
          PHOTO_PATHS.includes(pathname) ? 'max-w-photos' : 'max-w-4xl',
        )}
      >
        <SetupGate />
      </main>
      {/* Avisos */}
      <Toaster />
    </div>
  )
}
