import { Link } from 'react-router'

import type { InventorySummary } from '@/shared/api/inventory'
import { Alert, AlertDescription } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import { formatCount } from '@/shared/lib/format'

type DuplicatesSummaryProps = {
  duplicates: NonNullable<InventorySummary['duplicates']>
}

// As marcas da última rodada completa: de onde vem cada duplicata e quantas mídias sobram novas.
export function DuplicatesSummary({ duplicates }: DuplicatesSummaryProps) {
  return (
    <div className="mt-3 flex flex-col gap-1">
      <p className="font-medium text-foreground">Duplicatas</p>
      <p>
        {formatCount(duplicates.exact_in_library, 'exata', 'exatas')} contra a Biblioteca (mesmo
        conteúdo).
      </p>
      <p>
        {formatCount(duplicates.exact_in_inbox, 'exata', 'exatas')} dentro da entrada (mesmo
        conteúdo).
      </p>
      <p>
        {formatCount(duplicates.perceptual, 'perceptual', 'perceptuais')} (a mesma foto recomprimida
        ou reduzida).
      </p>
      <p>
        {formatCount(duplicates.new, 'mídia sobra', 'mídias sobram')} como{' '}
        {duplicates.new === 1 ? 'nova' : 'novas'}.
      </p>
      {duplicates.exact_in_library + duplicates.exact_in_inbox + duplicates.perceptual > 0 && (
        <div>
          <Button variant="outline" nativeButton={false} render={<Link to="/duplicates" />}>
            Revisar e mover as duplicatas
          </Button>
        </div>
      )}
      {!duplicates.library_compared && (
        <Alert>
          <AlertDescription>
            A comparação com a Biblioteca não aconteceu: o banco do digiKam não está configurado, e
            as marcas valem só dentro da entrada.
            <Button variant="link" nativeButton={false} render={<Link to="/config" />}>
              Abrir a Configuração
            </Button>
          </AlertDescription>
        </Alert>
      )}
    </div>
  )
}
