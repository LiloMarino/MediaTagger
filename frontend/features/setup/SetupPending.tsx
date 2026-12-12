import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Skeleton } from '@/shared/components/ui/skeleton'

// O que o passo mostra enquanto a página ainda não tem a configuração e o estado do assistente.
export function SetupPending({ error }: { error: Error | null }) {
  if (error) {
    return (
      <Alert variant="destructive">
        <AlertTitle>Não foi possível ler a configuração</AlertTitle>
        <AlertDescription>{error.message}</AlertDescription>
      </Alert>
    )
  }
  return <Skeleton className="h-96 w-full" />
}
