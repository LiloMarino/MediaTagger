import { FoldersStep } from '@/features/setup/FoldersStep'
import { SetupPending } from '@/features/setup/SetupPending'
import { useConfig } from '@/shared/api/config'
import { useSetup } from '@/shared/api/setup'

export function SetupFoldersPage() {
  const { data: config, error: configError } = useConfig()
  const { data: setup, error: setupError } = useSetup()

  if (!config || !setup) return <SetupPending error={configError ?? setupError} />
  return (
    <FoldersStep
      paths={config.config.paths}
      libraryOptions={config.library_options}
      steps={setup.steps}
    />
  )
}
