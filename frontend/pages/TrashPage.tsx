import { HistoryIcon } from 'lucide-react'
import { useState } from 'react'

import { useTrash } from '@/features/trash/api'
import { EmptyTrashDialog } from '@/features/trash/EmptyTrashDialog'
import { TrashGrid } from '@/features/trash/TrashGrid'
import { useCurrentJob } from '@/shared/api/jobs'
import { StageJobCard } from '@/shared/components/JobProgressCard'
import { PageHeader } from '@/shared/components/PageHeader'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { formatCount, formatSize } from '@/shared/lib/format'

export function TrashPage() {
  const { data: job } = useCurrentJob()
  const { data: trash, error } = useTrash(!job)
  const [emptyOpen, setEmptyOpen] = useState(false)

  return (
    <div className="flex flex-col gap-4">
      {/* Cabeçalho */}
      <PageHeader
        title="Lixeira"
        description="O que saiu do fluxo fica aqui até você esvaziar a Lixeira; restaure uma mídia ou a execução inteira."
        related={[{ to: '/history', label: 'Histórico', icon: HistoryIcon }]}
      />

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
      {!job && trash && trash.groups.length > 0 && <TrashGrid groups={trash.groups} />}

      <EmptyTrashDialog open={emptyOpen} onOpenChange={setEmptyOpen} />
    </div>
  )
}
