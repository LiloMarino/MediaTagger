import { type DiagnosticsReport, useDiagnostics } from '@/shared/api/diagnostics'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import { Card, CardContent } from '@/shared/components/ui/card'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Spinner } from '@/shared/components/ui/spinner'

type Check = DiagnosticsReport['checks'][number]

const STATUS_BADGE: Record<
  Check['status'],
  { label: string; variant: 'success' | 'warning' | 'destructive' }
> = {
  ok: { label: 'ok', variant: 'success' },
  warning: { label: 'aviso', variant: 'warning' },
  error: { label: 'erro', variant: 'destructive' },
}

function CheckRow({ check }: { check: Check }) {
  const badge = STATUS_BADGE[check.status]
  return (
    <li className="flex flex-col gap-1 px-4 py-3">
      <div className="flex items-center gap-2">
        <Badge variant={badge.variant}>{badge.label}</Badge>
        <span className="font-medium">{check.title}</span>
      </div>
      <p className="text-sm">{check.message}</p>
      {check.status !== 'ok' && check.action && (
        <p className="text-sm text-muted-foreground">O que fazer: {check.action}</p>
      )}
    </li>
  )
}

export function DiagnosticsPage() {
  const { data, error, isFetching, refetch } = useDiagnostics()

  return (
    <div className="flex flex-col gap-4">
      {/* Cabeçalho */}
      <div className="flex items-center justify-between gap-4">
        <h1 className="font-heading text-xl font-semibold">Diagnóstico</h1>
        <Button variant="outline" disabled={isFetching} onClick={() => void refetch()}>
          {isFetching && <Spinner />}
          Rodar de novo
        </Button>
      </div>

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
                <CheckRow key={check.id} check={check} />
              ))}
            </ul>
          </CardContent>
        </Card>
      )}
    </div>
  )
}
