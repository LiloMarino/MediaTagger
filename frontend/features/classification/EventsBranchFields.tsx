import { useEventsBranch } from '@/shared/api/classification'
import type { AppConfig } from '@/shared/api/config'
import { useConfigField } from '@/shared/api/configField'
import { EventsBranchField } from '@/shared/components/EventsBranchField'
import { Skeleton } from '@/shared/components/ui/skeleton'

type EventsBranchFieldsProps = {
  eventsBranch: AppConfig['classification']['events_branch']
  digikamDatabase: AppConfig['digikam']['database']
}

// O ramo dos eventos vem do banco do digiKam: sem banco escolhido, o campo nem aparece.
export function EventsBranchFields({ eventsBranch, digikamDatabase }: EventsBranchFieldsProps) {
  const field = useConfigField('classification.events_branch', eventsBranch)
  const info = useEventsBranch(digikamDatabase !== '')

  if (digikamDatabase === '') return null
  if (info.error) return <p className="text-sm text-muted-foreground">{info.error.message}</p>
  if (!info.data) return <Skeleton className="h-16 w-full" />
  return <EventsBranchField id="events-branch" info={info.data} field={field} />
}
