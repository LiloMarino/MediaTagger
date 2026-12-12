import { Link } from 'react-router'

import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import { formatCount } from '@/shared/lib/format'

type PendingCleanupAlertProps = {
  count: number
}

// O lote pula as fotos marcadas para descarte na Limpeza, pela decisão ou pela sugestão do app, até alguém decidir.
export function PendingCleanupAlert({ count }: PendingCleanupAlertProps) {
  return (
    <Alert>
      <AlertTitle>
        {formatCount(count, 'foto marcada na Limpeza', 'fotos marcadas na Limpeza')}
      </AlertTitle>
      <AlertDescription>
        {count === 1 ? 'Ela fica de fora' : 'Elas ficam de fora'} do lote até você decidir.
        <Button variant="link" nativeButton={false} render={<Link to="/cleanup" />}>
          Abrir a Limpeza
        </Button>
      </AlertDescription>
    </Alert>
  )
}
