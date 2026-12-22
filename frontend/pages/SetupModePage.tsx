import { ModeStep } from '@/features/setup/ModeStep'
import { SetupPending } from '@/features/setup/SetupPending'
import { useConfig } from '@/shared/api/config'

export function SetupModePage() {
  const { data: config, error } = useConfig()

  if (!config) return <SetupPending error={error} />
  return <ModeStep mode={config.config.library.mode} />
}
