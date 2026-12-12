import { ModelStep } from '@/features/setup/ModelStep'
import { SetupPending } from '@/features/setup/SetupPending'
import { useConfig } from '@/shared/api/config'

export function SetupModelPage() {
  const { data: config, error } = useConfig()

  if (!config) return <SetupPending error={error} />
  return <ModelStep baseUrl={config.config.model.base_url} />
}
