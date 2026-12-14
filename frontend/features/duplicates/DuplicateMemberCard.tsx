import { MediaThumbnail } from '@/shared/components/MediaThumbnail'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import { Checkbox } from '@/shared/components/ui/checkbox'
import { formatDateTimeShort, formatNumber, formatSize } from '@/shared/lib/format'

import type { GroupMember } from './api'

type DuplicateMemberCardProps = {
  member: GroupMember
  selected: boolean
  onSelectedChange: (selected: boolean) => void
  // Presente só onde a referência do grupo pode ser trocada por esta mídia.
  onMakeReference?: () => void
  // Presente na cópia que pode sair: decide que ela não é duplicata.
  onKeep?: () => void
}

// Na entrada, o caminho a partir dela; na Biblioteca, a pasta e o nome do arquivo (o caminho
// inteiro fica na dica).
function shownPath(member: GroupMember) {
  if (member.location === 'inbox') return member.relative_path
  return member.path.split(/[\\/]/).slice(-2).join('/')
}

// Uma mídia do grupo: a referência que fica, a cópia que se marca ou a mídia que nunca sai.
export function DuplicateMemberCard({
  member,
  selected,
  onSelectedChange,
  onMakeReference,
  onKeep,
}: DuplicateMemberCardProps) {
  const isCopy = member.role === 'copy'
  const resolution =
    member.width && member.height
      ? `${formatNumber(member.width)} × ${formatNumber(member.height)}`
      : null

  return (
    <li className="flex min-w-0 flex-col gap-1.5">
      {/* Papel da mídia no grupo */}
      <div className="flex min-h-5 flex-wrap items-center gap-1.5">
        {isCopy && (
          <Checkbox
            checked={selected}
            onCheckedChange={(checked) => onSelectedChange(checked)}
            aria-label={`Tirar ${member.relative_path}`}
          />
        )}
        {member.role === 'reference' && <Badge variant="success">Fica</Badge>}
        {member.role === 'protected' && member.location === 'inbox' && (
          <Badge variant="outline">Mantida</Badge>
        )}
        {member.location === 'library' && <Badge variant="outline">Na Biblioteca</Badge>}
        {member.match === 'identical' && <Badge variant="secondary">Idêntica</Badge>}
        {member.match === 'similar' && (
          <Badge variant="outline">Parecida, {formatNumber(member.similarity ?? 0)}%</Badge>
        )}
      </div>

      <MediaThumbnail
        className="w-full"
        src={`/api/duplicates/members/${member.member_id}/thumbnail`}
        video={member.media_kind === 'video'}
        duration={member.duration_seconds}
        caption={shownPath(member)}
        captionTitle={member.path}
        selected={isCopy && selected}
      />

      {/* Dados da mídia */}
      <p className="text-xs text-muted-foreground">
        {[
          resolution,
          formatSize(member.size),
          member.taken_at ? formatDateTimeShort(member.taken_at) : null,
        ]
          .filter(Boolean)
          .join(' · ')}
      </p>
      {member.has_sidecar && (
        <div>
          <Badge variant="outline">Com sidecar</Badge>
        </div>
      )}
      {(onMakeReference || onKeep) && (
        <div className="flex flex-wrap gap-1.5">
          {onMakeReference && (
            <Button variant="outline" size="xs" onClick={onMakeReference}>
              Deixar esta
            </Button>
          )}
          {onKeep && (
            <Button variant="outline" size="xs" onClick={onKeep}>
              Manter as duas
            </Button>
          )}
        </div>
      )}
    </li>
  )
}
