import { useConfig } from '@/api/config'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Skeleton } from '@/components/ui/skeleton'

import { ConfigForm } from './ConfigForm'

// A página resolve a query: o formulário só monta com a configuração já em mãos.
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
      <ConfigForm
        config={data.config}
        libraryOptions={data.library_options}
        defaultPrompt={data.default_prompt}
      />
    </div>
  )
}
