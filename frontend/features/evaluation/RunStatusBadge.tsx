import { Badge } from '@/shared/components/ui/badge'

import type { RunInfo } from './api'

const STATUS: Record<
  RunInfo['status'],
  { label: string; variant: 'default' | 'secondary' | 'success' | 'warning' | 'destructive' }
> = {
  queued: { label: 'na fila', variant: 'secondary' },
  running: { label: 'rodando', variant: 'default' },
  stopped: { label: 'parada', variant: 'secondary' },
  interrupted: { label: 'interrompida', variant: 'warning' },
  done: { label: 'concluída', variant: 'success' },
  failed: { label: 'com erro', variant: 'destructive' },
}

export function RunStatusBadge({ status }: { status: RunInfo['status'] }) {
  const { label, variant } = STATUS[status]
  return <Badge variant={variant}>{label}</Badge>
}
