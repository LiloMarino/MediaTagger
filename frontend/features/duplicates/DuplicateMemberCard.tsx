import { cn } from 'cn'
import { Columns2Icon } from 'lucide-react'
import type { KeyboardEvent } from 'react'

import { MediaThumbnail } from '@/shared/components/MediaThumbnail'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import { Checkbox } from '@/shared/components/ui/checkbox'
import { formatDateTimeShort, formatNumber, formatSize } from '@/shared/lib/format'

import type { GroupMember } from './api'
import { thumbnailUrl } from './mediaUrls'

type DuplicateMemberCardProps = {
  member: GroupMember
  selected: boolean
  onSelectedChange: (selected: boolean) => void
  // Presente na cópia que não é idêntica: abre a comparação com a referência.
  onCompare?: () => void
  // Presente só onde a referência do grupo pode ser trocada por esta mídia.
  onMakeReference?: () => void
  // Presente na cópia que pode sair: decide que ela não é duplicata.
  onKeep?: () => void
  // Uma tarefa em andamento trava as ações que mudam o grupo.
  locked?: boolean
}

// Na entrada, o caminho a partir dela; na Biblioteca, a pasta e o nome do arquivo (o caminho
// inteiro fica na dica).
function shownPath(member: GroupMember) {
  if (member.location === 'inbox') return member.relative_path
  return member.path.split(/[\\/]/).slice(-2).join('/')
}

// A semelhança com a referência, no selo da cópia.
function SimilarityBadge({ member }: { member: GroupMember }) {
  if (member.match === 'identical') return <Badge variant="secondary">Idêntica</Badge>
  if (member.match === 'similar')
    return <Badge variant="warning">Parecida · {formatNumber(member.similarity ?? 0)}%</Badge>
  return null
}

// Uma mídia do grupo: a referência que fica, a cópia que se marca (pela caixa ou clicando na
// miniatura) ou a mídia que nunca sai.
export function DuplicateMemberCard({
  member,
  selected,
  onSelectedChange,
  onCompare,
  onMakeReference,
  onKeep,
  locked = false,
}: DuplicateMemberCardProps) {
  const isCopy = member.role === 'copy'
  const resolution =
    member.width && member.height
      ? `${formatNumber(member.width)} × ${formatNumber(member.height)}`
      : null

  const toggleByKey = (event: KeyboardEvent) => {
    if (event.key !== 'Enter' && event.key !== ' ') return
    event.preventDefault()
    onSelectedChange(!selected)
  }

  return (
    <li className="flex min-w-0 flex-col gap-1.5">
      <MediaThumbnail
        className={cn('w-full', isCopy && 'cursor-pointer')}
        src={thumbnailUrl(member)}
        video={member.media_kind === 'video'}
        duration={member.duration_seconds}
        caption={shownPath(member)}
        captionTitle={member.path}
        selected={isCopy && selected}
        badge={
          <div className="flex flex-wrap items-center gap-1">
            {isCopy && (
              <Checkbox
                checked={selected}
                onCheckedChange={(checked) => onSelectedChange(checked)}
                onClick={(event) => event.stopPropagation()}
                aria-label={`Tirar ${member.relative_path}`}
              />
            )}
            {member.role === 'reference' && <Badge variant="success">Fica</Badge>}
            {member.role === 'protected' && member.location === 'inbox' && (
              <Badge variant="outline">Mantida</Badge>
            )}
            {member.location === 'library' && <Badge variant="outline">Biblioteca</Badge>}
            <SimilarityBadge member={member} />
          </div>
        }
        {...(isCopy && {
          role: 'button',
          tabIndex: 0,
          'aria-pressed': selected,
          'aria-label': `Marcar ${member.relative_path} para sair`,
          onClick: () => onSelectedChange(!selected),
          onKeyDown: toggleByKey,
        })}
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
      {(onCompare || onMakeReference || onKeep) && (
        <div className="flex flex-wrap gap-1.5">
          {onCompare && (
            <Button variant="outline" size="xs" onClick={onCompare}>
              <Columns2Icon data-icon="inline-start" />
              Comparar
            </Button>
          )}
          {onKeep && (
            <Button variant="outline" size="xs" disabled={locked} onClick={onKeep}>
              Manter as duas
            </Button>
          )}
          {onMakeReference && (
            <Button variant="ghost" size="xs" disabled={locked} onClick={onMakeReference}>
              Deixar esta
            </Button>
          )}
        </div>
      )}
    </li>
  )
}
