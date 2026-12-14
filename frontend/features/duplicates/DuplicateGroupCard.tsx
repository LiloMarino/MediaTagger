import { Card, CardContent } from '@/shared/components/ui/card'
import { formatCount } from '@/shared/lib/format'

import type { DuplicateGroup } from './api'
import { DuplicateMemberCard } from './DuplicateMemberCard'

type DuplicateGroupCardProps = {
  group: DuplicateGroup
  isSelected: (itemId: number) => boolean
  onSelectedChange: (itemId: number, selected: boolean) => void
  onMakeReference: (key: string, itemId: number) => void
  onKeep: (itemId: number) => void
}

// Um grupo de duplicatas: a referência primeiro e, depois, cada cópia com a semelhança a ela.
export function DuplicateGroupCard({
  group,
  isSelected,
  onSelectedChange,
  onMakeReference,
  onKeep,
}: DuplicateGroupCardProps) {
  const copies = group.members.filter((member) => member.role === 'copy').length

  return (
    <Card size="sm">
      <CardContent className="flex flex-col gap-3">
        <p className="text-sm text-muted-foreground">
          {formatCount(group.members.length, 'mídia', 'mídias')} iguais ou parecidas;{' '}
          {formatCount(copies, 'pode sair', 'podem sair')}.
        </p>
        <ul className="grid grid-cols-[repeat(auto-fill,minmax(10rem,1fr))] gap-4">
          {group.members.map((member) => {
            const itemId = member.item_id
            return (
              <DuplicateMemberCard
                key={member.member_id}
                member={member}
                selected={itemId !== null && isSelected(itemId)}
                onSelectedChange={(selected) =>
                  itemId !== null && onSelectedChange(itemId, selected)
                }
                onMakeReference={
                  !group.reference_locked && itemId !== null && member.role !== 'reference'
                    ? () => onMakeReference(group.key, itemId)
                    : undefined
                }
                onKeep={
                  itemId !== null && member.role === 'copy' ? () => onKeep(itemId) : undefined
                }
              />
            )
          })}
        </ul>
      </CardContent>
    </Card>
  )
}
