import { useIsFetching, useQueryClient } from '@tanstack/react-query'

import type { AppConfig } from '@/shared/api/config'
import { useConfigField } from '@/shared/api/configField'
import type { SetupStatus } from '@/shared/api/setup'
import { DatabaseField } from '@/shared/components/DatabaseField'
import { DiagnosticCheckRow } from '@/shared/components/DiagnosticCheckRow'
import { Button } from '@/shared/components/ui/button'
import { Spinner } from '@/shared/components/ui/spinner'

import { SetupStepFrame } from './SetupStepFrame'

type DigikamStepProps = {
  database: AppConfig['digikam']['database']
  setup: SetupStatus
}

// Passo 3: o banco do digiKam (vindo do digikamrc quando ele existe), as raízes da coleção e as
// opções de sidecar que o MediaTagger precisa.
export function DigikamStep({ database, setup }: DigikamStepProps) {
  const field = useConfigField('digikam.database', database)
  const queryClient = useQueryClient()
  const checking = useIsFetching({ queryKey: ['setup'] }) > 0

  // Avançar grava o banco que a tela mostra, também o que veio do digikamrc.
  async function save() {
    field.change(field.draft)
    return field.flush()
  }

  return (
    <SetupStepFrame
      step="digikam"
      title="O banco do digiKam"
      description="O MediaTagger lê o banco do digiKam, só para consulta, e entrega a mídia com as tags em sidecars XMP."
      blockedReason={setup.steps.database.message}
      onAdvance={save}
    >
      {/* Banco */}
      <DatabaseField field={field} />

      {/* Raízes da coleção */}
      <div className="flex flex-col gap-1">
        <p className="text-sm font-medium">Raízes da coleção</p>
        {setup.collection_roots.length > 0 ? (
          <ul className="text-sm text-muted-foreground">
            {setup.collection_roots.map((root) => (
              <li key={root}>{root}</li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted-foreground">
            Nenhuma raiz lida do banco ainda. Escolha o banco acima.
          </p>
        )}
      </div>

      {/* Opções de sidecar */}
      <div className="flex flex-col gap-2">
        <div className="flex items-center justify-between gap-2">
          <p className="text-sm font-medium">Opções de sidecar do digiKam</p>
          <Button
            variant="outline"
            size="sm"
            disabled={checking}
            onClick={() => void queryClient.invalidateQueries({ queryKey: ['setup'] })}
          >
            {checking && <Spinner />}
            Conferir de novo
          </Button>
        </div>
        <ul className="rounded-lg ring-1 ring-foreground/10">
          <DiagnosticCheckRow check={setup.sidecar} />
        </ul>
      </div>
    </SetupStepFrame>
  )
}
