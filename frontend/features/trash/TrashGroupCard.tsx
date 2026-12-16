import { MediaThumbnail } from '@/shared/components/MediaThumbnail'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'
import { formatCount, formatDateTime, formatSize } from '@/shared/lib/format'

import type { TrashGroup, TrashItem } from './api'

// O que cada tipo de execução diz de si na lixeira.
const KIND_TITLE: Record<TrashGroup['run_kind'], string> = {
  move_duplicates: 'Duplicatas',
  keep_duplicates: 'Duplicatas mantidas',
  cleanup: 'Limpeza',
  apply: 'Revisão',
  undo: 'Desfazer',
  restore: 'Restauração',
  empty_trash: 'Esvaziamento',
}

type TrashGroupCardProps = {
  group: TrashGroup
  onRestore: (operationIds: TrashItem['operation_id'][]) => void
}

// O que uma execução mandou para a lixeira: cada mídia com a miniatura, o caminho de origem e a
// restauração de uma só ou da execução inteira.
export function TrashGroupCard({ group, onRestore }: TrashGroupCardProps) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>
          {KIND_TITLE[group.run_kind]} · execução {group.run_id}
        </CardTitle>
        <CardDescription>
          {formatDateTime(group.trashed_at)} · {formatCount(group.items.length, 'mídia', 'mídias')}{' '}
          · {formatSize(group.size_bytes)}
        </CardDescription>
        <CardAction>
          <Button
            variant="outline"
            onClick={() => onRestore(group.items.map((item) => item.operation_id))}
          >
            Restaurar a execução
          </Button>
        </CardAction>
      </CardHeader>
      <CardContent>
        {/* Mídias */}
        <ul className="flex flex-col gap-2">
          {group.items.map((item) => (
            <li key={item.operation_id} className="flex items-start gap-3 rounded-lg border p-3">
              <MediaThumbnail
                src={
                  item.media_kind === 'photo'
                    ? `/api/trash/items/${item.operation_id}/thumbnail`
                    : null
                }
                video={item.media_kind === 'video'}
                caption={formatSize(item.size_bytes)}
              />
              <div className="flex min-w-0 flex-1 flex-col gap-1.5 text-sm">
                <p className="font-medium break-all">{item.origin_path}</p>
                {item.has_sidecar && (
                  <div>
                    <Badge variant="outline">Com sidecar</Badge>
                  </div>
                )}
              </div>
              <Button variant="outline" size="sm" onClick={() => onRestore([item.operation_id])}>
                Restaurar
              </Button>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  )
}
