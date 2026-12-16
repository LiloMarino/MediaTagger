import { HistoryIcon } from 'lucide-react'
import { useLayoutEffect, useRef, useState } from 'react'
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
import { type JobInfo, useCurrentJob } from '@/shared/api/jobs'
import { StageJobCard } from '@/shared/components/JobProgressCard'
import { NextStepCard } from '@/shared/components/NextStepCard'
import { PageHeader } from '@/shared/components/PageHeader'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/shared/components/ui/tabs'
import { formatCount, formatNumber } from '@/shared/lib/format'

type DuplicatesTab = 'groups' | 'kept'

// As tarefas que refazem os grupos: enquanto uma delas roda, a lista de grupos não vale.
const REGROUPING_KINDS: JobInfo['kind'][] = ['find_duplicates', 'inventory']

// Como o motivo dos botões travados chama a tarefa em curso.
const TASK_NAMES: Partial<Record<JobInfo['kind'], string>> = {
  find_duplicates: 'a busca',
  inventory: 'o inventário',
  move_duplicates: 'a retirada das cópias',
}

export function DuplicatesPage() {
  const [tab, setTab] = useState<DuplicatesTab>('groups')
  const { data: job } = useCurrentJob()
  const { data: config } = useConfig()
  const { data: flow } = useFlow()
  // As listas ficam vivas com qualquer tarefa; só a busca e o inventário refazem os grupos, e
  // então a lista de grupos espera o fim deles. A execução de "Tirar as cópias" deixa as listas
  // na tela, lidas a cada segundo.
  const moving = job?.kind === 'move_duplicates'
  const regrouping = job !== null && job !== undefined && REGROUPING_KINDS.includes(job.kind)
  // O motivo dos botões que mudam algo: o nome da tarefa em curso.
  const blockedBy = job ? (TASK_NAMES[job.kind] ?? 'a tarefa em curso') : null
  const { data: preview, error } = useDuplicatesPreview(!regrouping, moving)
  const groups = useDuplicateGroups(!regrouping, moving)
  const firstPage = groups.data?.pages[0]
  const kept = useKeptMedia(true, moving)

  // Cada aba guarda a rolagem da página de quando foi deixada, e a devolve ao voltar.
  const scrollByTab = useRef<Record<DuplicatesTab, number>>({ groups: 0, kept: 0 })
  const changeTab = (next: DuplicatesTab) => {
    scrollByTab.current[tab] = window.scrollY
    setTab(next)
  }
  useLayoutEffect(() => {
    window.scrollTo(0, scrollByTab.current[tab])
  }, [tab])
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
          Tirando as cópias: o andamento está no painel de tarefas, no topo.
        </p>
      ) : (
        <StageJobCard kinds={['find_duplicates', 'move_duplicates']} />
      )}

      {/* Erros da prévia, da busca e da execução */}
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

      {/* Abas */}
      <Tabs
        value={tab}
        onValueChange={(value: string) => changeTab(value === 'kept' ? 'kept' : 'groups')}
      >
        <TabsList aria-label="Filtro das duplicatas">
          <TabsTrigger value="groups" className="gap-2">
            Duplicatas
            {!regrouping && firstPage?.searched && (
              <Badge variant="secondary">{formatNumber(firstPage.total)}</Badge>
            )}
          </TabsTrigger>
          <TabsTrigger value="kept" className="gap-2">
            Mantidas
            {kept.data && <Badge variant="secondary">{formatNumber(kept.data.items.length)}</Badge>}
          </TabsTrigger>
        </TabsList>

        {/* Grupos: a lista fica montada com a aba escondida, e a seleção sobrevive à troca */}
        <TabsContent value="groups" keepMounted className="flex flex-col gap-4">
          {job && regrouping && (
            <p className="text-sm text-muted-foreground">
              {job.kind === 'find_duplicates' ? 'Buscando' : 'Inventariando a Entrada'}… a lista
              volta quando {TASK_NAMES[job.kind]} terminar.
            </p>
          )}
          {!regrouping && error && (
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
          {!regrouping && !error && (!preview || !firstPage) && (
            <Skeleton className="h-32 w-full" />
          )}
          {!regrouping && preview && firstPage && !firstPage.searched && (
            <p className="text-sm text-muted-foreground">
              A busca ainda não rodou. Ela roda ao inventariar a Entrada, e o botão do cartão de
              Semelhança roda a comparação a qualquer hora.
            </p>
          )}
          {!regrouping && preview && firstPage?.searched && firstPage.total === 0 && (
            <p className="text-sm text-muted-foreground">
              Nenhuma duplicata encontrada com a semelhança de agora.
            </p>
          )}
          {!regrouping && preview && firstPage && firstPage.total > 0 && (
            <DuplicatesList
              preview={preview}
              moving={move.isPending || moving}
              blockedBy={blockedBy}
              onMove={(itemIds, onDone) =>
                move.mutate(
                  { fingerprint: preview.fingerprint, item_ids: itemIds },
                  { onSuccess: onDone },
                )
              }
            />
          )}
        </TabsContent>

        {/* Mantidas */}
        <TabsContent value="kept" keepMounted>
          <KeptList
            active={tab === 'kept'}
            blockedBy={blockedBy}
            live={moving}
            onShowGroups={() => changeTab('groups')}
          />
        </TabsContent>
      </Tabs>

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
