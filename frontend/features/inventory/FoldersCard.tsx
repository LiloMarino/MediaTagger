import { type ConfigResponse } from '@/shared/api/config'
import { useConfigField } from '@/shared/api/configField'
import { PathField } from '@/shared/components/PathField'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'
import { FieldGroup } from '@/shared/components/ui/field'

type FoldersCardProps = {
  paths: ConfigResponse['config']['paths']
  libraryOptions: ConfigResponse['library_options']
}

// As duas pastas da etapa: de onde a mídia sai e para onde ela vai. Cada uma grava ao mudar.
export function FoldersCard({ paths, libraryOptions }: FoldersCardProps) {
  const inbox = useConfigField('paths.inbox', paths.inbox)
  const library = useConfigField('paths.library', paths.library)

  return (
    <Card>
      <CardHeader>
        <CardTitle>Pastas</CardTitle>
        <CardDescription>De onde a mídia sai e para onde ela vai.</CardDescription>
      </CardHeader>
      <CardContent>
        <FieldGroup>
          <PathField
            label="Pasta de entrada"
            description="Onde chega a mídia nova, fora da coleção do digiKam."
            kind="folder"
            field={inbox}
          />
          <PathField
            label="Biblioteca"
            description={
              libraryOptions.length > 1
                ? 'A pasta da coleção do digiKam, com uma subpasta por ano. O banco tem mais de uma raiz de coleção: escolha uma.'
                : 'A pasta da coleção do digiKam, com uma subpasta por ano.'
            }
            kind="folder"
            field={library}
            options={libraryOptions.length > 1 ? libraryOptions : undefined}
          />
        </FieldGroup>
      </CardContent>
    </Card>
  )
}
