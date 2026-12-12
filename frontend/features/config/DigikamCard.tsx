import type { AppConfig } from '@/shared/api/config'
import { useConfigField } from '@/shared/api/configField'
import { PathField } from '@/shared/components/PathField'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'

type DigikamCardProps = {
  database: AppConfig['digikam']['database']
}

// O banco do digiKam não pertence a uma etapa só: todas as que leem a coleção usam este.
export function DigikamCard({ database }: DigikamCardProps) {
  const field = useConfigField('digikam.database', database)

  return (
    <Card>
      <CardHeader>
        <CardTitle>digiKam</CardTitle>
        <CardDescription>O banco da coleção, lido só para consulta.</CardDescription>
      </CardHeader>
      <CardContent>
        <PathField
          label="Banco do digiKam"
          description="O arquivo digikam4.db."
          kind="file"
          extension=".db"
          field={field}
        />
      </CardContent>
    </Card>
  )
}
