import type { AppConfig } from '@/shared/api/config'
import { useConfigField } from '@/shared/api/configField'
import { LibraryModeField } from '@/shared/components/LibraryModeField'

import { SetupStepFrame } from './SetupStepFrame'

type ModeStepProps = {
  mode: AppConfig['library']['mode']
}

// Passo 2: com ou sem o digiKam. Sem ele, o passo do banco sai do assistente.
export function ModeStep({ mode }: ModeStepProps) {
  const field = useConfigField('library.mode', mode)

  // Avançar grava o modo que a tela mostra, também o que já vinha marcado.
  async function save() {
    field.change(field.draft)
    return field.flush()
  }

  return (
    <SetupStepFrame
      step="mode"
      title="O digiKam"
      description="Com o digiKam, o MediaTagger sugere as tags e entrega a mídia para ele. Sem o digiKam, o MediaTagger cuida das tags e das pastas sozinho. Dá para mudar depois, na Configuração."
      onAdvance={save}
    >
      <LibraryModeField field={field} />
    </SetupStepFrame>
  )
}
