import type { ReviewPhoto } from '@/shared/api/review'
import { MediaThumbnail } from '@/shared/components/MediaThumbnail'
import { Badge } from '@/shared/components/ui/badge'
import { Checkbox } from '@/shared/components/ui/checkbox'

const STATE_BADGE: Record<
  ReviewPhoto['state'],
  { label: string; variant: 'outline' | 'warning' | 'success' | 'destructive' }
> = {
  to_review: { label: 'A revisar', variant: 'outline' },
  edited: { label: 'Editada', variant: 'warning' },
  approved: { label: 'Aprovada', variant: 'success' },
  rejected: { label: 'Rejeitada', variant: 'destructive' },
}

// O nome da tag sem o ramo: `Evento/Natal` vira `Natal`.
function leafName(path: string) {
  return path.slice(path.lastIndexOf('/') + 1)
}

type PhotoGridProps = {
  photos: ReviewPhoto[]
  isSelected: (itemId: number) => boolean
  onSelectedChange: (itemId: number, selected: boolean) => void
}

// As fotos carregadas de um grupo, cada uma com o estado, as tags de agora e a escolha para a
// ação em lote; a mídia que o modelo apontou como diferente do grupo traz a tag dela no selo.
export function PhotoGrid({ photos, isSelected, onSelectedChange }: PhotoGridProps) {
  return (
    <ul className="grid grid-cols-[repeat(auto-fill,minmax(8rem,1fr))] gap-3">
      {photos.map((photo) => {
        const badge = STATE_BADGE[photo.state]
        return (
          <li key={photo.item_id} className="flex w-32 flex-col gap-1.5">
            <div className="flex items-center justify-between gap-2">
              <Checkbox
                checked={isSelected(photo.item_id)}
                onCheckedChange={(checked) => onSelectedChange(photo.item_id, checked)}
                aria-label={`Escolher ${photo.relative_path}`}
              />
              <Badge variant={badge.variant}>{badge.label}</Badge>
            </div>
            <MediaThumbnail
              src={`/api/inventory/items/${photo.item_id}/thumbnail`}
              video={photo.kind === 'video'}
              duration={photo.duration_seconds}
              caption={photo.relative_path}
              selected={isSelected(photo.item_id)}
              badge={
                photo.content_tag ? (
                  <Badge
                    variant="secondary"
                    className="max-w-24"
                    title={`Fora do grupo: ${photo.content_tag}`}
                  >
                    <span className="truncate">{leafName(photo.content_tag)}</span>
                  </Badge>
                ) : undefined
              }
            />
            {photo.tags.length === 0 ? (
              <p className="text-xs text-muted-foreground">Sem tags</p>
            ) : (
              <ul className="flex flex-col gap-1">
                {photo.tags.map((tag) => (
                  <li key={tag}>
                    <Badge variant="secondary" className="max-w-32" title={tag}>
                      <span className="truncate">{tag}</span>
                    </Badge>
                  </li>
                ))}
              </ul>
            )}
            {photo.failure_reason && (
              <p className="text-xs break-words text-muted-foreground">{photo.failure_reason}</p>
            )}
          </li>
        )
      })}
    </ul>
  )
}
