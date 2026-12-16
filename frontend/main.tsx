import { MutationCache, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router'

import App from './App.tsx'
import { TooltipProvider } from './shared/components/ui/tooltip.tsx'

import './index.css'

// Os dados só mudam por ações dentro do app: voltar à janela não pede nova leitura.
// Toda ação que muda algo atualiza as contagens da barra de cima e a lista de tarefas: uma ação
// que enfileira tarefa a faz aparecer ali, e o fim dela atualiza as telas.
const queryClient = new QueryClient({
  mutationCache: new MutationCache({
    onSuccess: () =>
      void queryClient.invalidateQueries({
        predicate: (query) => query.queryKey[0] === 'flow' || query.queryKey[0] === 'jobs',
      }),
  }),
  defaultOptions: { queries: { refetchOnWindowFocus: false } },
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <TooltipProvider>
        <BrowserRouter>
          <App />
        </BrowserRouter>
      </TooltipProvider>
    </QueryClientProvider>
  </StrictMode>,
)
