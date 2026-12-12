import { Link } from 'react-router'

import { DigikamCard } from '@/features/config/DigikamCard'
import { useConfig } from '@/shared/api/config'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import { Skeleton } from '@/shared/components/ui/skeleton'

// A página resolve a query: os campos só montam com a configuração já em mãos.
export function ConfigPage() {
  const { data, error } = useConfig()

  if (error) {
    return (
      <Alert variant="destructive">
        <AlertTitle>Não foi possível ler a configuração</AlertTitle>
        <AlertDescription>{error.message}</AlertDescription>
      </Alert>
    )
  }
  if (!data) return <Skeleton className="h-96 w-full" />

  return (
    <div className="flex flex-col gap-4">
      <h1 className="font-heading text-xl font-semibold">Configuração</h1>
      {!data.saved && (
        <Alert>
          <AlertTitle>Primeira configuração</AlertTitle>
          <AlertDescription>
            Ainda não há configuração salva.
            {data.config.digikam.database &&
              ' O banco do digiKam veio preenchido a partir da configuração dele.'}
            {data.config.paths.library &&
              ' A Biblioteca veio da raiz da coleção que o banco guarda.'}
          </AlertDescription>
        </Alert>
      )}
      <p className="text-sm text-muted-foreground">
        As pastas ficam na Entrada, a tolerância das duplicatas em Duplicatas, e o modelo, o prompt
        e os eventos em Avançado, na Classificação. Cada campo grava ao mudar.
      </p>
      <DigikamCard database={data.config.digikam.database} />
      <div>
        <Button variant="outline" nativeButton={false} render={<Link to="/diagnostics" />}>
          Abrir o Diagnóstico
        </Button>
      </div>
    </div>
  )
}
