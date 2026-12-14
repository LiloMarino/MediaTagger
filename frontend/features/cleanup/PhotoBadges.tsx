import { CheckIcon, XIcon } from 'lucide-react'
import type { ReactNode } from 'react'

import { Badge } from '@/shared/components/ui/badge'

import type { CleanupPhoto } from './api'
import { REASON_LABELS } from './labels'

type PhotoBadgesProps = {
  photo: Pick<CleanupPhoto, 'state' | 'reason'>
}

// O selo do estado da foto: a sugestão automática leva o motivo; a decisão de quem usa, o nome
// dela. Sem decisão e sem motivo, nada.
export function PhotoBadges({ photo }: PhotoBadgesProps) {
  const { state, reason } = photo
  if (state === 'auto' && reason) {
    return (
      <Badge variant="auto">
        <span className="truncate">Auto · {REASON_LABELS[reason]}</span>
      </Badge>
    )
  }
  if (state === 'discarded') {
    return (
      <Badge>
        <XIcon aria-hidden />
        Descartada
      </Badge>
    )
  }
  if (state === 'kept') {
    return (
      <BadgeOnPhoto>
        <Badge variant="success">
          <CheckIcon aria-hidden />
          Mantida
        </Badge>
      </BadgeOnPhoto>
    )
  }
  return null
}

// O selo de cor suave lê sobre a foto quando tem um fundo opaco por baixo.
function BadgeOnPhoto({ children }: { children: ReactNode }) {
  return <span className="rounded-4xl bg-card">{children}</span>
}
