import { FirstMediaStep } from '@/features/setup/FirstMediaStep'
import { SetupPending } from '@/features/setup/SetupPending'
import { useConfig } from '@/shared/api/config'
import { useSetup } from '@/shared/api/setup'

export function SetupFirstMediaPage() {
  const { data: config, error: configError } = useConfig()
  const { data: setup, error: setupError } = useSetup()

  if (!config || !setup) return <SetupPending error={configError ?? setupError} />
  return <FirstMediaStep inbox={config.config.paths.inbox} missingTools={setup.missing_tools} />
}
