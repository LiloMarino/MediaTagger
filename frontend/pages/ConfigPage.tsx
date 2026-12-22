import { StethoscopeIcon } from 'lucide-react'

import { DigikamCard } from '@/features/config/DigikamCard'
import { LibraryModeCard } from '@/features/config/LibraryModeCard'
import { useConfig } from '@/shared/api/config'
import { PageHeader } from '@/shared/components/PageHeader'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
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
      <PageHeader
        title="Configuração"
        description="Cada campo grava ao mudar; as pastas, a tolerância das duplicatas e o modelo ficam na etapa que usa cada um."
        related={[{ to: '/diagnostics', label: 'Diagnóstico', icon: StethoscopeIcon }]}
      />
      {!data.saved && (
        <Alert>
          <AlertTitle>Primeira configuração</AlertTitle>
          <AlertDescription>
            Ainda não há configuração salva.
            {data.config.library.mode === 'digikam' &&
              data.config.digikam.database &&
              ' O banco do digiKam veio preenchido a partir da configuração dele.'}
            {data.config.paths.library &&
              ' A Biblioteca veio da raiz da coleção que o banco guarda.'}
          </AlertDescription>
        </Alert>
      )}
      <LibraryModeCard mode={data.config.library.mode} />
      {/* Sem o digiKam, o banco dele não faz parte do app. */}
      {data.config.library.mode === 'digikam' && (
        <DigikamCard database={data.config.digikam.database} />
      )}
    </div>
  )
}
