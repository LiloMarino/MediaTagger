import { MediaThumbnail } from '@/shared/components/MediaThumbnail'
import { Badge } from '@/shared/components/ui/badge'
import { Checkbox } from '@/shared/components/ui/checkbox'

import type { DuplicateMoveItem } from './api'

type DuplicateRowProps = {
  item: DuplicateMoveItem
  selected: boolean
  onSelectedChange: (selected: boolean) => void
}

// Uma duplicata ao lado do original, com a escolha de movê-la.
export function DuplicateRow({ item, selected, onSelectedChange }: DuplicateRowProps) {
  const duplicateSrc =
    item.has_thumbnail && item.media_kind === 'photo'
      ? `/api/inventory/items/${item.item_id}/thumbnail`
      : null
  const originalSrc =
    item.original_kind === 'photo'
      ? `/api/duplicates/items/${item.item_id}/original-thumbnail`
      : null

  return (
    <li className="flex items-start gap-3 rounded-lg border p-3">
      <Checkbox
        className="mt-1"
        checked={selected}
        onCheckedChange={(checked) => onSelectedChange(checked)}
        aria-label={`Mover ${item.relative_path}`}
      />
      <MediaThumbnail src={duplicateSrc} video={item.media_kind === 'video'} caption="Duplicata" />
      <MediaThumbnail
        src={originalSrc}
        video={item.original_kind === 'video'}
        caption={
          item.original_location === 'library' ? 'Original na Biblioteca' : 'Original na entrada'
        }
      />
      <div className="flex min-w-0 flex-1 flex-col gap-1.5 text-sm">
        <p className="font-medium break-all">{item.relative_path}</p>
        <p className="text-xs break-all text-muted-foreground">Original: {item.original_path}</p>
        <div className="flex flex-wrap gap-1.5">
          {item.kind === 'exact' ? (
            <Badge variant="secondary">Exata</Badge>
          ) : (
            <Badge variant="outline">Perceptual, distância {item.distance}</Badge>
          )}
          {item.has_sidecar && <Badge variant="outline">Com sidecar</Badge>}
          {item.name_exists && (
            <Badge variant="warning">Nome já existe no destino: fica na entrada</Badge>
          )}
        </div>
      </div>
    </li>
  )
}
