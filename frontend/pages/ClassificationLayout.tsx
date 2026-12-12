import { Outlet, useLocation, useNavigate } from 'react-router'

import { AdvancedSettings } from '@/features/classification/AdvancedSettings'
import { useConfig } from '@/shared/api/config'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/shared/components/ui/tabs'

// Cada aba é uma rota; a rota do relatório e a da comparação ficam na aba Medir acerto.
const TABS = [
  { value: '/classification', label: 'Lote' },
  { value: '/classification/test', label: 'Uma foto' },
  { value: '/classification/evaluation', label: 'Medir acerto' },
]

function currentTab(pathname: string) {
  return (
    TABS.find((tab) => tab.value !== '/classification' && pathname.startsWith(tab.value))?.value ??
    '/classification'
  )
}

export function ClassificationLayout() {
  const { data: config, error } = useConfig()
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const tab = currentTab(pathname)

  return (
    <div className="flex flex-col gap-4">
      {/* Cabeçalho */}
      <div className="flex flex-col gap-1">
        <h1 className="font-heading text-xl font-semibold">Classificação</h1>
        <p className="text-sm text-muted-foreground">
          O modelo de visão responde a cada grupo de mídias do inventário que ainda não tem
          resposta.
        </p>
      </div>

      {/* Configuração do modelo e do ramo dos eventos */}
      {error && (
        <Alert variant="destructive">
          <AlertTitle>Não foi possível ler a configuração</AlertTitle>
          <AlertDescription>{error.message}</AlertDescription>
        </Alert>
      )}
      {!config && !error && <Skeleton className="h-16 w-full" />}
      {config && <AdvancedSettings config={config} />}

      {/* Abas */}
      <Tabs value={tab} onValueChange={(value: string) => void navigate(value)}>
        <TabsList>
          {TABS.map((item) => (
            <TabsTrigger key={item.value} value={item.value}>
              {item.label}
            </TabsTrigger>
          ))}
        </TabsList>
        <TabsContent value={tab} className="flex flex-col gap-4">
          <Outlet />
        </TabsContent>
      </Tabs>
    </div>
  )
}
