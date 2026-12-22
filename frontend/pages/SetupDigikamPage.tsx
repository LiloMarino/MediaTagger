import { Navigate } from 'react-router'

import { DigikamStep } from '@/features/setup/DigikamStep'
import { SetupPending } from '@/features/setup/SetupPending'
import { useConfig } from '@/shared/api/config'
import { useSetup } from '@/shared/api/setup'

export function SetupDigikamPage() {
  const { data: config, error: configError } = useConfig()
  const { data: setup, error: setupError } = useSetup()

  if (!config || !setup) return <SetupPending error={configError ?? setupError} />
  // Sem o digiKam, o passo do banco não existe, e o das pastas vem no lugar dele.
  if (config.config.library.mode !== 'digikam') return <Navigate to="/setup/folders" replace />
  return <DigikamStep database={config.config.digikam.database} setup={setup} />
}
