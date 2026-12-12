import { Link } from 'react-router'

import {
  isPreviewChanged,
  useDuplicateGroups,
  useDuplicatesPreview,
  useMoveDuplicates,
  useSearchDuplicates,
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
  // Com um trabalho rodando os grupos mudam: a prévia espera ele terminar.
  const { data: preview, error } = useDuplicatesPreview(!job)
  const groups = useDuplicateGroups(!job)
  const firstPage = groups.data?.pages[0]
  const move = useMoveDuplicates()
  const search = useSearchDuplicates()

  return (
    <div className="flex flex-col gap-4">
      {/* Cabeçalho */}
      <div className="flex flex-col gap-1">
        <h1 className="font-heading text-xl font-semibold">Duplicatas</h1>
        <p className="text-sm text-muted-foreground">
          Os grupos de fotos e vídeos iguais ou parecidos, cada um com a referência que fica e as
          cópias que podem sair. Nada é apagado: o arquivo vai para a Lixeira, e o Histórico desfaz.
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
      {config && (
        <ToleranceCard
          phashLimit={config.config.duplicates.phash_limit}
          onSearch={() => search.mutate()}
          searchDisabled={search.isPending || !!job}
          searching={search.isPending}
        />
      )}

      {/* Progresso do trabalho em curso */}
      <StageJobCard kinds={['find_duplicates', 'move_duplicates']} />

      {/* Erros da prévia, da busca e da execução */}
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
      {search.error && (
        <Alert variant="destructive">
          <AlertTitle>Não foi possível buscar</AlertTitle>
          <AlertDescription>{search.error.message}</AlertDescription>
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

      {/* Grupos */}
      {!job && (!preview || !firstPage) && !error && <Skeleton className="h-32 w-full" />}
      {!job && preview && firstPage && !firstPage.searched && (
        <p className="text-sm text-muted-foreground">
          A busca ainda não rodou. Ela roda ao inventariar a Entrada, e o botão Buscar de novo refaz
          a comparação a qualquer hora.
        </p>
      )}
      {!job && preview && firstPage?.searched && firstPage.total === 0 && (
        <p className="text-sm text-muted-foreground">
          Nenhuma duplicata encontrada com a tolerância de agora.
        </p>
      )}
      {!job && preview && firstPage && firstPage.total > 0 && (
        <DuplicatesList
          preview={preview}
          moving={move.isPending}
          onMove={(itemIds, onDone) =>
            move.mutate(
              { fingerprint: preview.fingerprint, item_ids: itemIds },
              { onSuccess: onDone },
            )
          }
        />
      )}
    </div>
  )
}
