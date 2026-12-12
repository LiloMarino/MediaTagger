import { type ConfigResponse } from '@/shared/api/config'
import { useConfigField } from '@/shared/api/configField'
import { FolderFields } from '@/shared/components/FolderFields'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'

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
        <FolderFields inbox={inbox} library={library} libraryOptions={libraryOptions} />
      </CardContent>
    </Card>
  )
}
