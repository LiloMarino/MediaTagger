import { MediaThumbnail } from '@/shared/components/MediaThumbnail'
import { Alert, AlertDescription } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import { Skeleton } from '@/shared/components/ui/skeleton'

import { useKeptMedia, useRestoreDuplicates } from './api'

// As mídias que a pessoa decidiu manter. "Voltar a ser duplicata" apaga a decisão e põe a busca
// na fila: a mídia volta ao grupo quando ela termina.
export function KeptList() {
  const kept = useKeptMedia(true)
  const restore = useRestoreDuplicates()

  if (kept.isPending) return <Skeleton className="h-32 w-full" />
  if (kept.error) {
    return (
      <Alert variant="destructive">
        <AlertDescription>{kept.error.message}</AlertDescription>
      </Alert>
    )
  }

  return (
    <div className="flex flex-col gap-4">
      {kept.data.items.length === 0 && (
        <p className="text-sm text-muted-foreground">Nenhuma mídia mantida.</p>
      )}
      {restore.error && (
        <Alert variant="destructive">
          <AlertDescription>{restore.error.message}</AlertDescription>
        </Alert>
      )}
      <ul className="grid grid-cols-[repeat(auto-fill,minmax(10rem,1fr))] gap-4">
        {kept.data.items.map((item) => (
          <li key={item.item_id} className="flex min-w-0 flex-col gap-1.5">
            <MediaThumbnail
              className="w-full"
              src={`/api/inventory/items/${item.item_id}/thumbnail`}
              video={item.media_kind === 'video'}
              caption={item.relative_path}
              captionTitle={item.path}
            />
            <div>
              <Button
                variant="outline"
                size="xs"
                disabled={restore.isPending}
                onClick={() => restore.mutate({ item_ids: [item.item_id] })}
              >
                Voltar a ser duplicata
              </Button>
            </div>
          </li>
        ))}
      </ul>
    </div>
  )
}
