import { MediaThumbnail } from '@/shared/components/MediaThumbnail'
import { Button } from '@/shared/components/ui/button'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/shared/components/ui/tooltip'
import type { GridSelection } from '@/shared/hooks/useGridSelection'
import { formatCount, formatDateTime, formatSize } from '@/shared/lib/format'
import { baseName } from '@/shared/lib/path'

import { thumbnailSrc } from './api'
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

type TrashGroupSectionProps = {
  group: TrashGroup
  // As props de seleção de cada mídia, vindas da grade que reúne todas as execuções.
  tileProps: GridSelection['tileProps']
  onOpen: (operationId: TrashItem['operation_id']) => void
  onRestore: (operationIds: TrashItem['operation_id'][]) => void
}

// O que uma execução mandou para a lixeira: as mídias numa grade e a restauração da execução
// inteira.
export function TrashGroupSection({ group, tileProps, onOpen, onRestore }: TrashGroupSectionProps) {
  const title = `${KIND_TITLE[group.run_kind]} · execução ${group.run_id}`

  return (
    <section role="group" aria-label={title} className="flex flex-col gap-2">
      {/* Cabeçalho */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-heading text-sm font-medium">
          {title}{' '}
          <span className="font-normal text-muted-foreground">
            · {formatDateTime(group.trashed_at)} ·{' '}
            {formatCount(group.items.length, 'mídia', 'mídias')} · {formatSize(group.size_bytes)}
          </span>
        </h2>
        <Button
          variant="outline"
          size="sm"
          onClick={() => onRestore(group.items.map((item) => item.operation_id))}
        >
          Restaurar a execução
        </Button>
      </div>
      {/* Mídias */}
      <div className="grid grid-cols-[repeat(auto-fill,minmax(8rem,1fr))] gap-3">
        {group.items.map((item) => (
          <Tooltip key={item.operation_id}>
            <TooltipTrigger
              render={
                <MediaThumbnail
                  {...tileProps(item.operation_id)}
                  className="w-full scroll-mt-40"
                  src={thumbnailSrc(item)}
                  video={item.media_kind === 'video'}
                  duration={item.duration_seconds}
                  caption={baseName(item.origin_path)}
                  onDoubleClick={() => onOpen(item.operation_id)}
                />
              }
            />
            <TooltipContent variant="hint">
              <span className="break-all">{item.origin_path}</span>
              <span>
                {formatSize(item.size_bytes)}
                {item.has_sidecar && ' · Com sidecar'}
              </span>
            </TooltipContent>
          </Tooltip>
        ))}
      </div>
    </section>
  )
}
