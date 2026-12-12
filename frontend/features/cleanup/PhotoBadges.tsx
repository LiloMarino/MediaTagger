import type { ReactNode } from 'react'

import { Badge } from '@/shared/components/ui/badge'

import type { CleanupPhoto } from './api'
import { REASON_LABELS } from './labels'

type PhotoBadgesProps = {
  photo: Pick<CleanupPhoto, 'decision' | 'reason'>
}

// Os selos da foto: a decisão de quem usa e o motivo da sugestão do app. Sem decisão, a sugestão
// aparece sozinha.
export function PhotoBadges({ photo }: PhotoBadgesProps) {
  const { decision, reason } = photo
  return (
    <div className="flex flex-col items-start gap-1">
      {decision === 'discard' && (
        <BadgeOnPhoto>
          <Badge variant="destructive">Descartar</Badge>
        </BadgeOnPhoto>
      )}
      {decision === 'keep' && (
        <BadgeOnPhoto>
          <Badge variant="success">Mantida</Badge>
        </BadgeOnPhoto>
      )}
      {reason && (
        <BadgeOnPhoto>
          <Badge variant={decision === null ? 'warning' : 'outline'}>{REASON_LABELS[reason]}</Badge>
        </BadgeOnPhoto>
      )}
    </div>
  )
}

// Os selos de cor suave leem sobre a foto quando têm um fundo opaco por baixo.
function BadgeOnPhoto({ children }: { children: ReactNode }) {
  return <span className="rounded-4xl bg-card">{children}</span>
}
