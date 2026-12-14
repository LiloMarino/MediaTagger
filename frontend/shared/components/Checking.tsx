import { Spinner } from '@/shared/components/ui/spinner'

export function Checking() {
  return (
    <p className="flex items-center gap-2 text-sm text-muted-foreground">
      <Spinner />
      Verificando o ambiente.
    </p>
  )
}
