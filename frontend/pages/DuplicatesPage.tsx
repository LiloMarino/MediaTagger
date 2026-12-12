import { Link } from 'react-router'

import {
  isPreviewChanged,
  useDuplicatesPreview,
  useMoveDuplicates,
} from '@/features/duplicates/api'
import { DuplicatesList } from '@/features/duplicates/DuplicatesList'
import { ToleranceCard } from '@/features/duplicates/ToleranceCard'
import { useConfig } from '@/shared/api/config'
import { useCurrentJob } from '@/shared/api/jobs'
import { StageJobCard } from '@/shared/components/JobProgressCard'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import { Skeleton } from '@/shared/components/ui/skeleton'

export function DuplicatesPage() {
  const { data: job } = useCurrentJob()
  const { data: config } = useConfig()
  // Com um trabalho rodando as marcas mudam a cada arquivo: a prévia espera ele terminar.
  const { data: preview, error, isFetching } = useDuplicatesPreview(!job)
  const move = useMoveDuplicates()

  return (
    <div className="flex flex-col gap-4">
      {/* Cabeçalho */}
      <div className="flex flex-col gap-1">
        <h1 className="font-heading text-xl font-semibold">Duplicatas</h1>
        <p className="text-sm text-muted-foreground">
          As duplicatas que a Entrada marcou, cada uma ao lado do original. Nada é apagado: o
          arquivo vai para a Lixeira, e o Histórico desfaz.
        </p>
        <div className="flex gap-2">
          <Button variant="link" nativeButton={false} render={<Link to="/inventory" />}>
            Voltar à Entrada
          </Button>
          <Button variant="link" nativeButton={false} render={<Link to="/history" />}>
            Abrir o Histórico
          </Button>
        </div>
      </div>

      {/* Tolerância */}
      {config && <ToleranceCard phashLimit={config.config.duplicates.phash_limit} />}

      {/* Progresso do trabalho em curso */}
      <StageJobCard kinds={['move_duplicates']} />

      {/* Erros da prévia e da execução */}
      {error && (
        <Alert variant="destructive">
          <AlertTitle>Não foi possível montar a prévia</AlertTitle>
          <AlertDescription>
            {error.message}
            <Button variant="link" nativeButton={false} render={<Link to="/inventory" />}>
              Abrir a Entrada
            </Button>
          </AlertDescription>
        </Alert>
      )}
      {move.error && (
        <Alert variant={isPreviewChanged(move.error) ? 'default' : 'destructive'}>
          <AlertTitle>
            {isPreviewChanged(move.error) ? 'A prévia mudou' : 'Não foi possível mover'}
          </AlertTitle>
          <AlertDescription>{move.error.message}</AlertDescription>
        </Alert>
      )}
      {move.isSuccess && !job && (
        <Alert>
          <AlertTitle>Execução concluída</AlertTitle>
          <AlertDescription>
            O relatório e o botão de desfazer estão no Histórico.
            <Button variant="link" nativeButton={false} render={<Link to="/history" />}>
              Abrir o Histórico
            </Button>
          </AlertDescription>
        </Alert>
      )}

      {/* Prévia */}
      {!job && !preview && !error && <Skeleton className="h-32 w-full" />}
      {!job && preview && isFetching && <Skeleton className="h-32 w-full" />}
      {!job && preview && !isFetching && preview.items.length === 0 && (
        <p className="text-sm text-muted-foreground">
          Nenhuma duplicata marcada. A marcação acontece na Entrada, ao inventariar.
        </p>
      )}
      {!job && preview && !isFetching && preview.items.length > 0 && (
        <DuplicatesList
          key={preview.fingerprint}
          preview={preview}
          moving={move.isPending}
          onMove={(itemIds) => move.mutate({ fingerprint: preview.fingerprint, item_ids: itemIds })}
        />
      )}
    </div>
  )
}
