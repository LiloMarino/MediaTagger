import { EventsStep } from '@/features/setup/EventsStep'
import { SetupPending } from '@/features/setup/SetupPending'
import { catalogConfigured, useConfig } from '@/shared/api/config'

export function SetupEventsPage() {
  const { data: config, error } = useConfig()

  if (!config) return <SetupPending error={error} />
  return (
    <EventsStep
      eventsBranch={config.config.classification.events_branch}
      catalogReady={catalogConfigured(config.config)}
      mode={config.config.library.mode}
    />
  )
}
