import { Card, CardContent } from '@/shared/components/ui/card'
import { formatCount } from '@/shared/lib/format'

import type { DuplicateGroup } from './api'
import { DuplicateMemberCard } from './DuplicateMemberCard'

type DuplicateGroupCardProps = {
  group: DuplicateGroup
  isSelected: (itemId: number) => boolean
  onSelectedChange: (itemId: number, selected: boolean) => void
  onCompare: (memberPath: string) => void
  onMakeReference: (key: string, itemId: number) => void
  onKeep: (itemId: number) => void
  locked: boolean
}

// Um grupo de duplicatas numa linha: a referência na coluna da esquerda e, ao lado, cada cópia
// com a semelhança a ela.
export function DuplicateGroupCard({
  group,
  isSelected,
  onSelectedChange,
  onCompare,
  onMakeReference,
  onKeep,
  locked,
}: DuplicateGroupCardProps) {
  const reference = group.members.find((member) => member.role === 'reference')
  const others = group.members.filter((member) => member.role !== 'reference')
  const leaving = others.filter(
    (member) => member.role === 'copy' && member.item_id !== null && isSelected(member.item_id),
  ).length

  return (
    <Card size="sm">
      <CardContent className="grid gap-4 md:grid-cols-[260px_1fr]">
        {/* Referência */}
        {reference && (
          <ul className="rounded-lg bg-muted/50 p-3">
            <DuplicateMemberCard member={reference} selected={false} onSelectedChange={() => {}} />
          </ul>
        )}

        {/* Cópias */}
        <div className="flex min-w-0 flex-col gap-3">
          <p className="text-sm text-muted-foreground">
            <b className="font-semibold text-foreground">
              {formatCount(group.members.length, 'mídia', 'mídias')}
            </b>{' '}
            ·{' '}
            {leaving > 0
              ? `${formatCount(leaving, 'sai', 'saem')} com a seleção de agora`
              : 'nenhuma marcada'}
          </p>
          <ul className="grid grid-cols-[repeat(auto-fill,minmax(230px,260px))] gap-4">
            {others.map((member) => {
              const itemId = member.item_id
              const isCopy = member.role === 'copy'
              return (
                <DuplicateMemberCard
                  key={member.path}
                  member={member}
                  selected={itemId !== null && isSelected(itemId)}
                  onSelectedChange={(selected) =>
                    itemId !== null && onSelectedChange(itemId, selected)
                  }
                  onCompare={
                    isCopy && member.match === 'similar' ? () => onCompare(member.path) : undefined
                  }
                  onMakeReference={
                    !group.reference_locked && itemId !== null
                      ? () => onMakeReference(group.key, itemId)
                      : undefined
                  }
                  onKeep={itemId !== null && isCopy ? () => onKeep(itemId) : undefined}
                  locked={locked}
                />
              )
            })}
          </ul>
        </div>
      </CardContent>
    </Card>
  )
}
