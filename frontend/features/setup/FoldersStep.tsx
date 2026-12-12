import type { ConfigResponse } from '@/shared/api/config'
import { useConfigField } from '@/shared/api/configField'
import type { SetupStatus } from '@/shared/api/setup'
import { FolderFields } from '@/shared/components/FolderFields'

import { SetupStepFrame } from './SetupStepFrame'

type FoldersStepProps = {
  paths: ConfigResponse['config']['paths']
  libraryOptions: ConfigResponse['library_options']
  steps: SetupStatus['steps']
}

// Passo 4: a pasta de entrada e a Biblioteca. A Biblioteca já vem preenchida quando o banco tem
// uma raiz só.
export function FoldersStep({ paths, libraryOptions, steps }: FoldersStepProps) {
  const inbox = useConfigField('paths.inbox', paths.inbox)
  const library = useConfigField('paths.library', paths.library)

  // Avançar grava as duas pastas que a tela mostra, também a Biblioteca sugerida.
  async function save() {
    inbox.change(inbox.draft)
    library.change(library.draft)
    const saved = await Promise.all([inbox.flush(), library.flush()])
    return saved.every(Boolean)
  }

  const blockedReason = [steps.inbox.message, steps.library.message].filter(Boolean).join(' ')

  return (
    <SetupStepFrame
      step="folders"
      title="As pastas"
      description="De onde a mídia sai e para onde ela vai. Nada é movido agora: a mídia só muda de pasta quando você aplica a revisão, com uma prévia antes."
      blockedReason={blockedReason}
      onAdvance={save}
    >
      <FolderFields inbox={inbox} library={library} libraryOptions={libraryOptions} />
    </SetupStepFrame>
  )
}
