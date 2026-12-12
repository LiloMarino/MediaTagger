import { useState } from 'react'
import { Link } from 'react-router'

import { useLibraryTags } from '@/shared/api/library'
import { type ReviewEvent, useReviewEvent } from '@/shared/api/review'
import { EventType } from '@/shared/components/EventType'
import { Alert, AlertDescription } from '@/shared/components/ui/alert'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import { Combobox } from '@/shared/components/ui/combobox'
import { Input } from '@/shared/components/ui/input'
import { formatCount, formatDateTimeShort } from '@/shared/lib/format'

const MAX_NAME_LENGTH = 60

type EventHeaderProps = {
  event: ReviewEvent
  // O ramo de eventos da configuração; sem ele o evento só pode ser marcado "sem evento".
  branch: string | null
}

// Os tipos que já existem sob o ramo, pelo nome.
function branchChildren(paths: string[], branch: string) {
  const prefix = `${branch}/`
  return paths
    .filter((path) => path.startsWith(prefix) && !path.slice(prefix.length).includes('/'))
    .map((path) => path.slice(prefix.length))
}

function Decision({ decision }: { decision: NonNullable<ReviewEvent['decision']> }) {
  if (decision.state === 'no_event') return <Badge variant="secondary">Sem evento</Badge>
  return (
    <div className="flex flex-col gap-1">
      <span className="flex items-center gap-1.5">
        <Badge variant="success">Aprovado</Badge>
        {decision.tag_path}
        {decision.is_new && <Badge variant="warning">Tag nova</Badge>}
      </span>
      {decision.is_new && (
        <span className="text-xs text-muted-foreground">
          Esta tag ainda não existe no digiKam: ela nasce quando as fotos forem levadas para a
          Biblioteca.
        </span>
      )}
    </div>
  )
}

// O cabeçalho de um grupo de evento: o mosaico, o período, o tipo sugerido pelo modelo e a decisão
// da pessoa sobre o evento.
export function EventHeader({ event, branch }: EventHeaderProps) {
  const review = useReviewEvent()
  const [newName, setNewName] = useState('')
  const { data: tags } = useLibraryTags(branch !== null)
  const children =
    branch !== null && tags
      ? branchChildren(
          tags.map((tag) => tag.path),
          branch,
        )
      : []

  const decide = (request: Parameters<typeof review.mutate>[0]['request']) =>
    review.mutate({ eventId: event.id, request })
  const trimmedName = newName.trim()

  return (
    <div className="flex flex-col gap-3 sm:flex-row">
      {/* Mosaico */}
      <img
        src={`/api/events/${event.id}/mosaic`}
        alt={`Mosaico do evento de ${formatDateTimeShort(event.starts_at)}`}
        loading="lazy"
        className="size-32 shrink-0 rounded-md bg-muted object-contain"
      />

      <div className="flex min-w-0 flex-1 flex-col gap-3 text-sm">
        {/* Período e tipo sugerido */}
        <div className="flex flex-col gap-1">
          <p>
            {formatDateTimeShort(event.starts_at)} a {formatDateTimeShort(event.ends_at)}
            <span className="text-muted-foreground">
              {' '}
              ({formatCount(event.photo_count, 'foto', 'fotos')} no evento)
            </span>
          </p>
          <p className="flex items-center gap-1.5">
            <span className="text-muted-foreground">Tipo sugerido:</span>
            <EventType event={event} />
          </p>
        </div>

        {/* Decisão e ações */}
        {event.decision ? (
          <div className="flex flex-wrap items-center gap-3">
            <Decision decision={event.decision} />
            <Button
              variant="outline"
              size="sm"
              disabled={review.isPending}
              onClick={() => decide({ action: 'revert' })}
            >
              Voltar para a revisar
            </Button>
          </div>
        ) : (
          <div className="flex flex-col gap-2">
            {branch === null ? (
              <Alert>
                <AlertDescription>
                  Escolha o ramo de eventos em Avançado, na Classificação, para aprovar um tipo.
                  <Button
                    variant="link"
                    nativeButton={false}
                    render={<Link to="/classification" />}
                  >
                    Abrir a Classificação
                  </Button>
                </AlertDescription>
              </Alert>
            ) : (
              <>
                <div className="flex flex-wrap items-center gap-2">
                  {event.status === 'suggestion' && (
                    <Button
                      size="sm"
                      disabled={review.isPending}
                      onClick={() => decide({ action: 'approve_suggestion' })}
                    >
                      Aprovar o tipo sugerido
                    </Button>
                  )}
                  <Combobox
                    className="w-56"
                    items={children}
                    value={null}
                    onValueChange={(name) => name !== null && decide({ action: 'set_type', name })}
                    placeholder="Escolher outro tipo"
                    emptyText="Nenhum tipo no ramo."
                    disabled={review.isPending}
                  />
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Input
                    className="w-56"
                    value={newName}
                    maxLength={MAX_NAME_LENGTH}
                    onChange={(changed) => setNewName(changed.target.value)}
                    placeholder="Nome de um tipo novo"
                    aria-label="Nome de um tipo novo"
                  />
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={trimmedName === '' || review.isPending}
                    onClick={() => decide({ action: 'set_type', name: trimmedName })}
                  >
                    Usar o nome
                  </Button>
                </div>
              </>
            )}
            <div>
              <Button
                variant="outline"
                size="sm"
                disabled={review.isPending}
                onClick={() => decide({ action: 'no_event' })}
              >
                Sem evento
              </Button>
            </div>
          </div>
        )}

        {review.error && (
          <Alert variant="destructive">
            <AlertDescription>{review.error.message}</AlertDescription>
          </Alert>
        )}
      </div>
    </div>
  )
}
