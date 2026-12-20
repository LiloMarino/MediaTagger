import { ExpandIcon } from 'lucide-react'

import type { ReviewDecision, ReviewGroup } from '@/shared/api/review'
import { InfoHint } from '@/shared/components/InfoHint'
import { MediaThumbnail } from '@/shared/components/MediaThumbnail'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import type { GridSelection } from '@/shared/hooks/useGridSelection'

import { GroupDecisionButtons } from './GroupDecisionButtons'
import { GroupSuggestion } from './GroupSuggestion'
import { formatCounts, formatSpan, similarReason } from './labels'

type ReviewGroupCellProps = {
  group: ReviewGroup
  // As props do quadro que a grade entrega: a referência, o papel de opção, a seleção e o clique.
  tile: ReturnType<GridSelection['tileProps']>
  disabled: boolean
  onOpen: () => void
  onDecide: (decision: ReviewDecision, tag?: string) => void
  onRevert: () => void
}

// Um grupo na grade: as capas, as contagens, a sugestão, de onde ela veio e as decisões.
export function ReviewGroupCell({
  group,
  tile,
  disabled,
  onOpen,
  onDecide,
  onRevert,
}: ReviewGroupCellProps) {
  const { selected, ...divProps } = tile

  return (
    <div
      {...divProps}
      data-selected={selected || undefined}
      aria-label={`Grupo de ${formatSpan(group)}`}
      className="flex scroll-mt-40 flex-col gap-2 rounded-lg bg-card p-2 shadow-mount outline-none hover:shadow-mount-hover focus-visible:ring-3 focus-visible:ring-selection data-selected:bg-selection-tint data-selected:ring-2 data-selected:ring-selection data-selected:focus-visible:ring-3"
      onDoubleClick={onOpen}
    >
      {/* Capas */}
      <div className="grid grid-cols-2 gap-1">
        {group.covers.map((cover) => (
          <MediaThumbnail
            key={cover.item_id}
            className="w-full"
            src={`/api/inventory/items/${cover.item_id}/thumbnail`}
            video={cover.kind === 'video'}
          />
        ))}
      </div>

      {/* Contagens e horário */}
      <div className="flex flex-col text-xs text-muted-foreground">
        <span className="font-medium text-foreground">{formatSpan(group)}</span>
        <span>{formatCounts(group)}</span>
      </div>

      {/* Sugestão, origem e atenção */}
      <div className="flex flex-wrap items-center gap-1">
        <GroupSuggestion group={group} />
        {group.level === 0 && (
          <span className="flex items-center gap-0.5">
            <Badge variant="outline">Fotos parecidas</Badge>
            <InfoHint>
              <p>Tag sugerida pelas fotos parecidas da Biblioteca, sem o modelo de visão.</p>
              <p>{similarReason(group)}</p>
            </InfoHint>
          </span>
        )}
        {group.level === 1 && <Badge variant="outline">Modelo</Badge>}
        {group.level === 2 && <Badge variant="outline">Modelo maior</Badge>}
        {group.attention && (
          <span className="flex items-center gap-0.5">
            <Badge variant="warning">Atenção</Badge>
            <InfoHint>
              <p>{group.attention}</p>
            </InfoHint>
          </span>
        )}
      </div>

      {/* Tag ideal que o digiKam ainda não tem */}
      {group.situation === 'suggested' && group.ideal_tag && (
        <Badge variant="suggested" className="max-w-full" title={group.ideal_tag}>
          <span className="truncate">Tag sugerida: {group.ideal_tag}</span>
        </Badge>
      )}

      {/* Decisões */}
      <div
        className="mt-auto flex flex-wrap items-end justify-between gap-1.5"
        onClick={(event) => event.stopPropagation()}
        onDoubleClick={(event) => event.stopPropagation()}
      >
        <GroupDecisionButtons
          group={group}
          disabled={disabled}
          onDecide={onDecide}
          onRevert={onRevert}
        />
        <Button size="icon-sm" variant="ghost" aria-label="Abrir o grupo" onClick={onOpen}>
          <ExpandIcon />
        </Button>
      </div>
    </div>
  )
}
