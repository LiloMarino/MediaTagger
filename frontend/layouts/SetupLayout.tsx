import { Outlet } from 'react-router'

import { BrandMark } from './BrandMark'

// O assistente de primeiro uso ocupa a janela com a barra só com a marca: o fluxo ainda não é
// o caminho de quem chega.
export function SetupLayout() {
  return (
    <div className="min-h-screen bg-background text-foreground">
      {/* Barra com a marca */}
      <header className="surface-bar sticky top-0 z-40 flex h-[58px] items-center px-[18px]">
        <span className="flex items-center gap-2.5 text-base font-bold tracking-tight">
          <BrandMark />
        </span>
      </header>
      {/* Passo atual */}
      <main className="mx-auto max-w-2xl px-4 py-8">
        <Outlet />
      </main>
    </div>
  )
}
