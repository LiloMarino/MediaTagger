import { useLibraryMode } from '@/shared/api/config'
import { useDiagnostics } from '@/shared/api/diagnostics'
import { DiagnosticCheckRow } from '@/shared/components/DiagnosticCheckRow'
import { PageHeader } from '@/shared/components/PageHeader'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import { Card, CardContent } from '@/shared/components/ui/card'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Spinner } from '@/shared/components/ui/spinner'

export function DiagnosticsPage() {
  const { data, error, isFetching, refetch } = useDiagnostics()
  const withDigikam = useLibraryMode() === 'digikam'

  return (
    <div className="flex flex-col gap-4">
      {/* Cabeçalho */}
      <PageHeader
        title="Diagnóstico"
        description={
          withDigikam
            ? 'Confere se o ambiente está pronto: a configuração, o servidor do modelo, as ferramentas e o banco do digiKam.'
            : 'Confere se o ambiente está pronto: a configuração, o servidor do modelo e as ferramentas.'
        }
        action={
          <Button variant="outline" disabled={isFetching} onClick={() => void refetch()}>
            {isFetching && <Spinner />}
            Rodar de novo
          </Button>
        }
      />

      {isFetching && (
        <p className="text-sm text-muted-foreground">
          Verificando. Se o servidor estiver carregando o modelo, a prova com a imagem pode levar
          alguns minutos.
        </p>
      )}

      {error && (
        <Alert variant="destructive">
          <AlertTitle>Não foi possível rodar o diagnóstico</AlertTitle>
          <AlertDescription>{error.message}</AlertDescription>
        </Alert>
      )}

      {/* Linhas das checagens */}
      {!data && !error && <Skeleton className="h-80 w-full" />}
      {data && (
        <Card>
          <CardContent className="px-0">
            <ul className="divide-y">
              {data.checks.map((check) => (
                <DiagnosticCheckRow key={check.id} check={check} />
              ))}
            </ul>
          </CardContent>
        </Card>
      )}
    </div>
  )
}
