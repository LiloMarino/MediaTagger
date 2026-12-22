import { Link } from 'react-router'

import { useLibraryMode } from '@/shared/api/config'
import type { InventorySummary } from '@/shared/api/inventory'
import { SectionHeading } from '@/shared/components/SectionHeading'
import { Alert, AlertDescription } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import { formatCount } from '@/shared/lib/format'

type DuplicatesSummaryProps = {
  // `null` enquanto nenhuma busca de duplicatas rodou.
  duplicates: InventorySummary['duplicates']
}

// Os grupos da última busca de duplicatas: quantos são, quantas cópias podem sair e de onde vêm.
export function DuplicatesSummary({ duplicates }: DuplicatesSummaryProps) {
  const mode = useLibraryMode()
  if (duplicates === null) {
    return (
      <div className="flex flex-col gap-1">
        <SectionHeading>Duplicatas</SectionHeading>
        <p>Falta buscar: a busca de duplicatas ainda não rodou para esta entrada.</p>
        <div>
          <Button variant="outline" nativeButton={false} render={<Link to="/duplicates" />}>
            Abrir as duplicatas
          </Button>
        </div>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-1">
      <SectionHeading>Duplicatas</SectionHeading>
      <p>
        {formatCount(duplicates.groups, 'grupo', 'grupos')}, com{' '}
        {formatCount(duplicates.copies, 'cópia que pode sair', 'cópias que podem sair')}.
      </p>
      <p>
        {formatCount(duplicates.exact_in_library, 'idêntica', 'idênticas')} a mídia da Biblioteca e{' '}
        {formatCount(duplicates.exact_in_inbox, 'idêntica', 'idênticas')} dentro da entrada;{' '}
        {formatCount(duplicates.perceptual, 'parecida', 'parecidas')} (a mesma foto recomprimida ou
        reduzida).
      </p>
      <p>
        {formatCount(duplicates.new, 'mídia sobra', 'mídias sobram')} como{' '}
        {duplicates.new === 1 ? 'nova' : 'novas'}.
      </p>
      {duplicates.copies > 0 && (
        <div>
          <Button variant="outline" nativeButton={false} render={<Link to="/duplicates" />}>
            Ver os grupos de duplicatas
          </Button>
        </div>
      )}
      {!duplicates.library_compared && (
        <Alert>
          <AlertDescription>
            A comparação com a Biblioteca não aconteceu:{' '}
            {mode === 'digikam'
              ? 'o banco do digiKam não está configurado'
              : 'a Biblioteca não está configurada'}
            , e os grupos valem só dentro da entrada.
            <Button variant="link" nativeButton={false} render={<Link to="/config" />}>
              Abrir a Configuração
            </Button>
          </AlertDescription>
        </Alert>
      )}
    </div>
  )
}
