import type { ReviewDecision, ReviewGroup } from '@/shared/api/review'
import { Button } from '@/shared/components/ui/button'
import { Kbd } from '@/shared/components/ui/kbd'

import { ALTERNATIVE_KEYS, canPickAlternative, hasOpenMedia } from './labels'

type GroupDecisionButtonsProps = {
  group: ReviewGroup
  disabled: boolean
  onDecide: (decision: ReviewDecision, tag?: string) => void
  onRevert: () => void
}

// As decisões sobre um grupo: aceitar a sugestão, trocar por uma das alternativas (teclas 1 a 3),
// ficar sem tag. O grupo sem mídia a decidir oferece só o "Desfazer".
export function GroupDecisionButtons({
  group,
  disabled,
  onDecide,
  onRevert,
}: GroupDecisionButtonsProps) {
  if (!hasOpenMedia(group)) {
    return (
      <div className="flex flex-wrap gap-1.5">
        <Button size="sm" variant="outline" disabled={disabled} onClick={onRevert}>
          Desfazer
        </Button>
      </div>
    )
  }

  const alternatives = canPickAlternative(group)
    ? group.alternatives.slice(0, ALTERNATIVE_KEYS)
    : []

  return (
    <div className="flex flex-wrap gap-1.5">
      <Button size="sm" disabled={disabled} onClick={() => onDecide('accept')}>
        Aceitar <Kbd>Enter</Kbd>
      </Button>
      {alternatives.map((alternative, index) => (
        <Button
          key={alternative}
          size="sm"
          variant="outline"
          disabled={disabled}
          title={`Trocar a tag do grupo por ${alternative}`}
          onClick={() => onDecide('alternative', alternative)}
        >
          <span className="max-w-32 truncate">{alternative}</span> <Kbd>{index + 1}</Kbd>
        </Button>
      ))}
      <Button size="sm" variant="outline" disabled={disabled} onClick={() => onDecide('no_tag')}>
        Sem tag <Kbd>S</Kbd>
      </Button>
    </div>
  )
}
