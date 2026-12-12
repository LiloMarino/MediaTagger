import { useState } from 'react'
import { Link } from 'react-router'

import { useTrash } from '@/features/trash/api'
import type { TrashItem } from '@/features/trash/api'
import { EmptyTrashDialog } from '@/features/trash/EmptyTrashDialog'
import { RestoreDialog } from '@/features/trash/RestoreDialog'
import { TrashGroupCard } from '@/features/trash/TrashGroupCard'
import { useCurrentJob } from '@/shared/api/jobs'
import { StageJobCard } from '@/shared/components/JobProgressCard'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { formatCount, formatSize } from '@/shared/lib/format'

export function TrashPage() {
  const { data: job } = useCurrentJob()
  const { data: trash, error } = useTrash(!job)
  // As mídias que o diálogo de restauração mostra; vazio com o diálogo fechado.
  const [restoring, setRestoring] = useState<TrashItem['operation_id'][]>([])
  const [emptyOpen, setEmptyOpen] = useState(false)

  return (
    <div className="flex flex-col gap-4">
      {/* Cabeçalho */}
      <div className="flex flex-col gap-1">
        <h1 className="font-heading text-xl font-semibold">Lixeira</h1>
        <p className="text-sm text-muted-foreground">
          O que saiu do fluxo (duplicatas tiradas e mídia rejeitada) fica aqui, agrupado pela
          execução que mandou. Restaure uma mídia ou a execução inteira; só ao esvaziar a lixeira os
          arquivos são apagados de vez.
        </p>
        <div>
          <Button variant="link" nativeButton={false} render={<Link to="/history" />}>
            Abrir o Histórico
          </Button>
        </div>
      </div>

      {/* Progresso do trabalho em curso */}
      <StageJobCard kinds={['restore', 'empty_trash']} />

      {/* Erro da lista */}
      {error && (
        <Alert variant="destructive">
          <AlertTitle>Não foi possível ler a lixeira</AlertTitle>
          <AlertDescription>{error.message}</AlertDescription>
        </Alert>
      )}

      {/* Resumo e esvaziar */}
      {!job && trash && trash.media > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm">
            {formatCount(trash.media, 'mídia', 'mídias')} na lixeira, {formatSize(trash.size_bytes)}
            .
          </p>
          <Button variant="destructive" onClick={() => setEmptyOpen(true)}>
            Esvaziar a lixeira
          </Button>
        </div>
      )}

      {/* Execuções */}
      {!job && !trash && !error && <Skeleton className="h-24 w-full" />}
      {!job && trash?.groups.length === 0 && (
        <p className="text-sm text-muted-foreground">A lixeira está vazia.</p>
      )}
      {!job &&
        trash?.groups.map((group) => (
          <TrashGroupCard key={group.run_id} group={group} onRestore={setRestoring} />
        ))}

      <RestoreDialog operationIds={restoring} onClose={() => setRestoring([])} />
      <EmptyTrashDialog open={emptyOpen} onOpenChange={setEmptyOpen} />
    </div>
  )
}
