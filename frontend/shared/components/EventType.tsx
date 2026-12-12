import type { ClassificationEvent } from '@/shared/api/classification'
import { Badge } from '@/shared/components/ui/badge'

type EventTypeProps = {
  event: Pick<
    ClassificationEvent,
    'status' | 'failure_reason' | 'is_new' | 'suggested_name' | 'event_type'
  >
}

// O tipo que o modelo sugeriu para um evento: a resposta, o tipo novo com o nome sugerido ou a
// falha com o motivo.
export function EventType({ event }: EventTypeProps) {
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
