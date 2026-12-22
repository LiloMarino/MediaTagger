import { useEventsBranch } from '@/shared/api/classification'
import type { AppConfig } from '@/shared/api/config'
import { useConfigField } from '@/shared/api/configField'
import { EventsBranchField } from '@/shared/components/EventsBranchField'
import { Skeleton } from '@/shared/components/ui/skeleton'

type EventsBranchFieldsProps = {
  eventsBranch: AppConfig['classification']['events_branch']
  // O modo já tem de onde ler as tags (o banco do digiKam, ou a Biblioteca sem ele).
  catalogReady: boolean
}

// O ramo dos eventos vem das tags do catálogo: sem de onde lê-las, o campo nem aparece.
export function EventsBranchFields({ eventsBranch, catalogReady }: EventsBranchFieldsProps) {
  const field = useConfigField('classification.events_branch', eventsBranch)
  const info = useEventsBranch(catalogReady)

  if (!catalogReady) return null
  if (info.error) return <p className="text-sm text-muted-foreground">{info.error.message}</p>
  if (!info.data) return <Skeleton className="h-16 w-full" />
  return <EventsBranchField id="events-branch" info={info.data} field={field} />
}
