import { Link } from 'react-router'

import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import { formatCount } from '@/shared/lib/format'

type PendingDuplicatesAlertProps = {
  count: number
}

// O lote pula as duplicatas marcadas; elas só entram depois de movidas ou desmarcadas na tela Duplicatas.
export function PendingDuplicatesAlert({ count }: PendingDuplicatesAlertProps) {
  return (
    <Alert>
      <AlertTitle>
        {formatCount(count, 'foto marcada como duplicata', 'fotos marcadas como duplicata')}
      </AlertTitle>
      <AlertDescription>
        {count === 1 ? 'Ela fica de fora' : 'Elas ficam de fora'} do lote. Confira na tela
        Duplicatas.
        <Button variant="link" nativeButton={false} render={<Link to="/duplicates" />}>
          Abrir as Duplicatas
        </Button>
      </AlertDescription>
    </Alert>
  )
}
