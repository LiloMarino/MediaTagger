import { HistoryIcon } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'

import {
  isPreviewChanged,
  useDuplicateGroups,
  useDuplicatesPreview,
  useKeptMedia,
  useMoveDuplicates,
  useSearchDuplicates,
} from '@/features/duplicates/api'
import { DuplicatesList } from '@/features/duplicates/DuplicatesList'
import { KeptList } from '@/features/duplicates/KeptList'
import { ToleranceCard } from '@/features/duplicates/ToleranceCard'
import { useConfig } from '@/shared/api/config'
import { useFlow } from '@/shared/api/flow'
import { useCurrentJob } from '@/shared/api/jobs'
import { StageJobCard } from '@/shared/components/JobProgressCard'
import { NextStepCard } from '@/shared/components/NextStepCard'
import { PageHeader } from '@/shared/components/PageHeader'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Tabs, TabsList, TabsTrigger } from '@/shared/components/ui/tabs'
import { formatCount } from '@/shared/lib/format'

type DuplicatesTab = 'groups' | 'kept'

export function DuplicatesPage() {
  const [tab, setTab] = useState<DuplicatesTab>('groups')
  const { data: job } = useCurrentJob()
  const { data: config } = useConfig()
  const { data: flow } = useFlow()
  // A execução de "Tirar as cópias" deixa a lista na tela, lida a cada segundo; qualquer outra
  // tarefa (a busca) muda os grupos inteiros, e a lista espera ela terminar.
  const moving = job?.kind === 'move_duplicates'
  const listed = !job || moving
  const { data: preview, error } = useDuplicatesPreview(listed, moving)
  const groups = useDuplicateGroups(listed, moving)
  const firstPage = groups.data?.pages[0]
  const kept = useKeptMedia(listed, moving)
  const move = useMoveDuplicates()
  const search = useSearchDuplicates()

  return (
    <div className="flex flex-col gap-4">
      {/* Cabeçalho */}
      <PageHeader
        title="Duplicatas"
        description="Em cada grupo a referência fica e as cópias marcadas vão para a Lixeira, de onde voltam."
        back={{ to: '/inventory', label: 'Entrada' }}
        related={[{ to: '/history', label: 'Histórico', icon: HistoryIcon }]}
      />

      {/* Semelhança */}
      {config && (
        <ToleranceCard
          phashLimit={config.config.duplicates.phash_limit}
          maxSimilarity={config.config.duplicates.max_similarity}
          lastSearch={firstPage}
          onSearch={() => search.mutate()}
          searchDisabled={search.isPending || !!job}
          searching={search.isPending || job?.kind === 'find_duplicates'}
        />
      )}

      {/* Progresso da busca; o da execução fica no painel de tarefas do topo */}
      {moving ? (
        <p className="text-sm text-muted-foreground">
          Tirando as cópias: o andamento está no painel de tarefas, no topo. A busca, manter, trocar
          a referência e voltar a ser duplicata esperam a tarefa terminar.
        </p>
      ) : (
        <StageJobCard kinds={['find_duplicates', 'move_duplicates']} />
      )}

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

      {/* Filtro */}
      {listed && !error && (
        <Tabs
          value={tab}
          onValueChange={(value: string) => {
            if (value === 'groups' || value === 'kept') setTab(value)
          }}
        >
          <TabsList aria-label="Filtro das duplicatas">
            <TabsTrigger value="groups">Duplicatas</TabsTrigger>
            <TabsTrigger value="kept">
              {kept.data ? `Mantidas (${kept.data.items.length})` : 'Mantidas'}
            </TabsTrigger>
          </TabsList>
        </Tabs>
      )}

      {/* Mantidas */}
      {listed && !error && tab === 'kept' && (
        <KeptList locked={!!job} live={moving} onShowGroups={() => setTab('groups')} />
      )}

      {/* Grupos */}
      {tab === 'groups' && listed && (!preview || !firstPage) && !error && (
        <Skeleton className="h-32 w-full" />
      )}
      {tab === 'groups' && listed && preview && firstPage && !firstPage.searched && (
        <p className="text-sm text-muted-foreground">
          A busca ainda não rodou. Ela roda ao inventariar a Entrada, e o botão do cartão de
          Semelhança roda a comparação a qualquer hora.
        </p>
      )}
      {tab === 'groups' && listed && preview && firstPage?.searched && firstPage.total === 0 && (
        <p className="text-sm text-muted-foreground">
          Nenhuma duplicata encontrada com a semelhança de agora.
        </p>
      )}
      {tab === 'groups' && listed && preview && firstPage && firstPage.total > 0 && (
        <DuplicatesList
          preview={preview}
          moving={move.isPending || moving}
          locked={!!job}
          onMove={(itemIds, onDone) =>
            move.mutate(
              { fingerprint: preview.fingerprint, item_ids: itemIds },
              { onSuccess: onDone },
            )
          }
        />
      )}

      {/* Próxima etapa */}
      <NextStepCard
        to="/cleanup"
        step="Limpeza"
        action="Ir para a Limpeza"
        summary={
          flow &&
          formatCount(flow.cleanup, 'foto marcada para descarte', 'fotos marcadas para descarte')
        }
      />
    </div>
  )
}
