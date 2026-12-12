import { EventsStep } from '@/features/setup/EventsStep'
import { SetupPending } from '@/features/setup/SetupPending'
import { useConfig } from '@/shared/api/config'

export function SetupEventsPage() {
  const { data: config, error } = useConfig()

  if (!config) return <SetupPending error={error} />
  return (
    <EventsStep
      eventsBranch={config.config.classification.events_branch}
      digikamDatabase={config.config.digikam.database}
    />
  )
}
