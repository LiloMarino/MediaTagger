import type { AppConfig } from '@/shared/api/config'
import { useConfigField } from '@/shared/api/configField'
import { LibraryModeField } from '@/shared/components/LibraryModeField'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'

type LibraryModeCardProps = {
  mode: AppConfig['library']['mode']
}

export function LibraryModeCard({ mode }: LibraryModeCardProps) {
  const field = useConfigField('library.mode', mode)

  return (
    <Card>
      <CardHeader>
        <CardTitle>Acervo</CardTitle>
        <CardDescription>
          Quem cuida das tags e das pastas da Biblioteca: o digiKam ou o próprio MediaTagger.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <LibraryModeField field={field} />
      </CardContent>
    </Card>
  )
}
