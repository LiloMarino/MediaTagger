import { Link } from 'react-router'

import { type ClassificationEvent, useClassificationEvents } from '@/api/classification'
import type { AppConfig } from '@/api/config'
import { useLibraryTags } from '@/api/library'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { formatCount, formatDateTimeShort, formatNumber } from '@/pages/format'

import { CountRow } from './CountRow'

type EventsCardProps = {
  branch: AppConfig['events']['branch']
  digikamDatabase: AppConfig['digikam']['database']
  // Com um lote rodando, as contagens e a lista são atualizadas a cada segundo.
  running: boolean
}

function EventType({ event }: { event: ClassificationEvent }) {
  if (event.status === null) return <span className="text-muted-foreground">Aguardando</span>
  if (event.status === 'failure') {
    return (
      <span className="flex flex-col items-start gap-1">
        <Badge variant="destructive">Falhou</Badge>
        <span className="text-xs text-muted-foreground">{event.failure_reason}</span>
      </span>
    )
  }
  if (event.is_new) {
    return (
      <span className="flex items-center gap-1.5">
        <Badge variant="warning">Novo</Badge>
        {event.suggested_name}
      </span>
    )
  }
  return <span>{event.event_type}</span>
}

// Por que a etapa de eventos não roda: sem ramo, ou com um ramo que a árvore do digiKam não tem.
function BranchWarning({ branch, digikamDatabase }: Pick<EventsCardProps, 'branch' | 'digikamDatabase'>) {
  const tags = useLibraryTags(digikamDatabase !== '' && branch !== null)

  const reason =
    branch === null || branch === ''
      ? 'Nenhum ramo de eventos está escolhido.'
      : tags.data && !tags.data.some((tag) => tag.path === branch)
        ? `O ramo "${branch}" não existe na árvore do digiKam.`
        : null
  if (reason === null) return null

  return (
    <Alert>
      <AlertTitle>A etapa de eventos não roda</AlertTitle>
      <AlertDescription>
        {reason} Escolha o ramo na Configuração para o lote perguntar o tipo de cada evento.
        <Button variant="link" nativeButton={false} render={<Link to="/config" />}>
          Abrir a Configuração
        </Button>
      </AlertDescription>
    </Alert>
  )
}

// Os eventos que o lote achou pelo tempo e o tipo que o modelo sugeriu para cada um.
export function EventsCard({ branch, digikamDatabase, running }: EventsCardProps) {
  const { data: overview, error } = useClassificationEvents(running)

  return (
    <Card>
      <CardHeader>
        <CardTitle>Eventos</CardTitle>
        <CardDescription>
          No fim do lote, as fotos com horário confiável (EXIF, ou nome com data e hora) seguidas no
          tempo viram um evento. O modelo vê um mosaico do evento e sugere o tipo; o nome sugerido
          para um tipo novo é só uma sugestão.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <BranchWarning branch={branch} digikamDatabase={digikamDatabase} />
        {error && (
          <Alert variant="destructive">
            <AlertTitle>Não foi possível ler os eventos</AlertTitle>
            <AlertDescription>{error.message}</AlertDescription>
          </Alert>
        )}
        {overview && overview.events === 0 && (
          <p className="text-sm text-muted-foreground">Nenhum evento achado ainda.</p>
        )}
        {overview && (
          <>
            <div className="flex flex-col gap-2 text-sm">
              <CountRow
                label="Fotos em eventos"
                count={overview.photos_in_events}
                of={overview.eligible_photos}
                hint={
                  <p>
                    Fotos elegíveis que ficaram em algum evento. Exemplo: 150 de 200 (75%) quer
                    dizer que 150 das 200 fotos entraram num evento.
                  </p>
                }
              />
              <CountRow
                label="Fotos avulsas"
                count={overview.standalone_photos}
                of={overview.eligible_photos}
                hint={
                  <p>
                    Fotos sem horário confiável (data só do arquivo ou só do dia) ou em grupos
                    pequenos demais para ser um evento. Não passam pelo modelo de eventos.
                  </p>
                }
              />
              <CountRow
                label="Com tipo que já existe"
                count={overview.listed_type}
                of={overview.events}
                hint={
                  <p>
                    O modelo escolheu um dos tipos já existentes no ramo. Exemplo: 8 de 10 (80%)
                    quer dizer que 8 dos 10 eventos acharam um tipo pronto.
                  </p>
                }
              />
              <CountRow
                label="Com tipo novo"
                count={overview.new_type}
                of={overview.events}
                hint={
                  <p>
                    O modelo disse que nenhum tipo da lista serve e sugeriu um nome, que passa
                    pela revisão antes de virar tag. Muitos tipos novos podem indicar que a lista
                    de tipos está curta.
                  </p>
                }
              />
              <CountRow
                label="Falharam"
                count={overview.failed}
                of={overview.events}
                hint={
                  <p>
                    A resposta veio fora do formato, o servidor falhou ou o evento ficou sem
                    miniatura. Quanto mais perto de 0, melhor; "Tentar de novo as falhas" as manda
                    de volta ao modelo.
                  </p>
                }
              />
              <CountRow
                label="Esperam resposta"
                count={overview.waiting}
                of={overview.events}
                hint={<p>Eventos que o modelo ainda não respondeu.</p>}
              />
            </div>

            {overview.items.length > 0 && (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Mosaico</TableHead>
                    <TableHead>Período</TableHead>
                    <TableHead>Fotos</TableHead>
                    <TableHead>Tipo sugerido</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {overview.items.map((event) => (
                    <TableRow key={event.id}>
                      <TableCell>
                        <img
                          src={`/api/events/${event.id}/mosaic`}
                          alt={`Mosaico do evento de ${formatDateTimeShort(event.starts_at)}`}
                          loading="lazy"
                          className="size-24 rounded-md bg-muted object-contain"
                        />
                      </TableCell>
                      <TableCell className="whitespace-normal">
                        {formatDateTimeShort(event.starts_at)} a{' '}
                        {formatDateTimeShort(event.ends_at)}
                      </TableCell>
                      <TableCell>{formatCount(event.photo_count, 'foto', 'fotos')}</TableCell>
                      <TableCell className="whitespace-normal">
                        <EventType event={event} />
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
            {overview.events > overview.items.length && (
              <p className="text-sm text-muted-foreground">
                Mostrando os primeiros {formatNumber(overview.items.length)} de{' '}
                {formatNumber(overview.events)} eventos.
              </p>
            )}
          </>
        )}
      </CardContent>
    </Card>
  )
}
