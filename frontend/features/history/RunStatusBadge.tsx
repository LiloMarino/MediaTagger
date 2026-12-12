import type { JournalRunInfo } from '@/shared/api/history'
import { Badge } from '@/shared/components/ui/badge'

const STATUS: Record<
  JournalRunInfo['status'],
  { label: string; variant: 'secondary' | 'success' | 'warning' | 'destructive' }
> = {
  running: { label: 'Em andamento', variant: 'secondary' },
  done: { label: 'Concluída', variant: 'success' },
  stopped: { label: 'Parada', variant: 'warning' },
  interrupted: { label: 'Interrompida', variant: 'warning' },
  failed: { label: 'Falhou', variant: 'destructive' },
}

export function RunStatusBadge({ status }: { status: JournalRunInfo['status'] }) {
  const { label, variant } = STATUS[status]
  return <Badge variant={variant}>{label}</Badge>
}
