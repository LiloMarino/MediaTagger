import type { DiagnosticsReport } from '@/shared/api/diagnostics'
import { Badge } from '@/shared/components/ui/badge'

export type DiagnosticCheck = DiagnosticsReport['checks'][number]

const STATUS_BADGE: Record<
  DiagnosticCheck['status'],
  { label: string; variant: 'success' | 'warning' | 'destructive' }
> = {
  ok: { label: 'ok', variant: 'success' },
  warning: { label: 'aviso', variant: 'warning' },
  error: { label: 'erro', variant: 'destructive' },
}

// Uma checagem do diagnóstico: o estado, o nome, o que ela achou e, fora do ok, o que fazer.
export function DiagnosticCheckRow({ check }: { check: DiagnosticCheck }) {
  const badge = STATUS_BADGE[check.status]
  return (
    <li className="flex flex-col gap-1 px-4 py-3">
      <div className="flex items-center gap-2">
        <Badge variant={badge.variant}>{badge.label}</Badge>
        <span className="font-medium">{check.title}</span>
      </div>
      <p className="text-sm">{check.message}</p>
      {check.status !== 'ok' && check.action && (
        <p className="text-sm text-muted-foreground">O que fazer: {check.action}</p>
      )}
    </li>
  )
}
