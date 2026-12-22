import { Navigate } from 'react-router'

import { TagsCard } from '@/features/tags/TagsCard'
import { useConfig } from '@/shared/api/config'
import { PageHeader } from '@/shared/components/PageHeader'
import { Skeleton } from '@/shared/components/ui/skeleton'

// A tela de tags existe só sem o digiKam: com ele, as tags são editadas no digiKam.
export function TagsPage() {
  const { data } = useConfig()

  if (!data) return <Skeleton className="h-96 w-full" />
  if (data.config.library.mode === 'digikam') return <Navigate to="/" replace />
  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        title="Tags"
        description="As tags que o modelo pode sugerir e que a Revisão usa. Sem o digiKam, é aqui que elas são criadas, renomeadas e apagadas."
      />
      <TagsCard />
    </div>
  )
}
