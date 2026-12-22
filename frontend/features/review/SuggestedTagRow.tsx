import { useState } from 'react'
import { toast } from 'sonner'

import { useLibraryMode } from '@/shared/api/config'
import {
  type SuggestedTag,
  type SuggestionDecision,
  useDecideSuggestedTag,
} from '@/shared/api/review'
import { InfoHint } from '@/shared/components/InfoHint'
import { Alert, AlertDescription } from '@/shared/components/ui/alert'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import { formatCount } from '@/shared/lib/format'

import { SuggestedTagRenameDialog } from './SuggestedTagRenameDialog'

type SuggestedTagRowProps = {
  suggestion: SuggestedTag
}

// Uma tag sugerida com as três decisões: criar e aplicar, renomear ou recusar.
export function SuggestedTagRow({ suggestion }: SuggestedTagRowProps) {
  const [renaming, setRenaming] = useState(false)
  const decide = useDecideSuggestedTag()
  const mode = useLibraryMode()

  const send = (decision: SuggestionDecision, newName?: string) =>
    decide.mutate(
      { key: suggestion.key, decision, newName },
      {
        onSuccess: (result) => {
          setRenaming(false)
          toast(
            decision === 'refuse'
              ? 'Tag sugerida recusada: os grupos ficam com a escolha do modelo.'
              : `Tag aplicada em ${formatCount(result.changed, 'mídia', 'mídias')}.`,
          )
        },
      },
    )

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1.5">
        <Badge variant="suggested">{suggestion.name}</Badge>
        <span className="text-sm text-muted-foreground">
          {formatCount(suggestion.groups, 'grupo', 'grupos')},{' '}
          {formatCount(suggestion.media, 'mídia', 'mídias')} a revisar
        </span>
        <div className="flex flex-wrap items-center gap-1.5">
          <Button size="sm" disabled={decide.isPending} onClick={() => send('create')}>
            Criar e aplicar
          </Button>
          <Button
            size="sm"
            variant="outline"
            disabled={decide.isPending}
            onClick={() => setRenaming(true)}
          >
            Renomear
          </Button>
          <Button
            size="sm"
            variant="outline"
            disabled={decide.isPending}
            onClick={() => send('refuse')}
          >
            Recusar
          </Button>
          <InfoHint>
            <p>
              Criar e aplicar acrescenta esta tag, como rascunho, às mídias de todos os grupos que a
              pediram, junto das tags que cada um já tem, e aprova essas mídias.{' '}
              {mode === 'digikam'
                ? 'A tag só nasce no digiKam na Aplicação.'
                : 'A tag entra na lista de tags.'}
            </p>
            <p>
              Recusar tira a sugestão da tela e devolve cada grupo à escolha do modelo; o mesmo nome
              não volta a ser sugerido.
            </p>
          </InfoHint>
        </div>
      </div>
      {decide.error && !renaming && (
        <Alert variant="destructive">
          <AlertDescription>{decide.error.message}</AlertDescription>
        </Alert>
      )}

      {/* Caminho editável */}
      {renaming && (
        <SuggestedTagRenameDialog
          suggestedPath={suggestion.name}
          pending={decide.isPending}
          error={decide.error?.message ?? null}
          onConfirm={(path) => send('rename', path)}
          onClose={() => {
            setRenaming(false)
            decide.reset()
          }}
        />
      )}
    </div>
  )
}
