import type { AppConfig } from '@/shared/api/config'
import { useConfigField } from '@/shared/api/configField'
import { DatabaseField } from '@/shared/components/DatabaseField'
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

export function DigikamCard({ database }: DigikamCardProps) {
  const field = useConfigField('digikam.database', database)

  return (
    <Card>
      <CardHeader>
        <CardTitle>digiKam</CardTitle>
        <CardDescription>O banco da coleção, lido só para consulta.</CardDescription>
      </CardHeader>
      <CardContent>
        <DatabaseField field={field} />
      </CardContent>
    </Card>
  )
}
