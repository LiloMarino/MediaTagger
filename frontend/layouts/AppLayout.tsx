import { Outlet } from 'react-router'

import { useRefreshOnJobChange } from '@/shared/api/jobs'
import { Toaster } from '@/shared/components/ui/sonner'

import { TopBar } from './TopBar'

export function AppLayout() {
  useRefreshOnJobChange()

  return (
    <div className="min-h-screen bg-background text-foreground">
      {/* Barra de cima */}
      <TopBar />
      {/* Tela atual */}
      <main className="mx-auto max-w-4xl px-4 py-6">
        <Outlet />
      </main>
      {/* Avisos */}
      <Toaster />
    </div>
  )
}
