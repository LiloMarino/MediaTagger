import { useState } from 'react'
import { Link } from 'react-router'

import { ReviewGroupCard } from '@/features/review/ReviewGroupCard'
import { SuggestedTagsCard } from '@/features/review/SuggestedTagsCard'
import { type ReviewFilter, useReviewGroups, useReviewSummary } from '@/shared/api/review'
import { CountRow } from '@/shared/components/CountRow'
import { PageHeader } from '@/shared/components/PageHeader'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Tabs, TabsList, TabsTrigger } from '@/shared/components/ui/tabs'
import { formatCount, formatProportion } from '@/shared/lib/format'

// Os grupos vêm todos de uma vez, sem as mídias; a tela mostra uma página deles e abre mais a pedido.
const GROUPS_PER_PAGE = 25

// A aba "Precisa de atenção" é o recorte "a revisar" só com os grupos marcados pela classificação.
type ReviewTab = 'pending' | 'attention' | 'approved' | 'rejected'

const TABS: { value: ReviewTab; label: string; empty: string }[] = [
  { value: 'pending', label: 'A revisar', empty: 'Nada a revisar agora.' },
  { value: 'attention', label: 'Precisa de atenção', empty: 'Nenhum grupo pede atenção agora.' },
  { value: 'approved', label: 'Aprovadas', empty: 'Nenhuma foto aprovada ainda.' },
  { value: 'rejected', label: 'Rejeitadas', empty: 'Nenhuma foto rejeitada.' },
]

const ATTENTION_NOTE =
  'Grupos em que o modelo tem pouca confiança ou em que as fotos parecidas do acervo apontam para outra tag. O número entre parênteses conta grupos, não fotos.'

export function ReviewPage() {
  const [tab, setTab] = useState<ReviewTab>('pending')
  const [visibleGroups, setVisibleGroups] = useState(GROUPS_PER_PAGE)
  const { data: summary, error: summaryError } = useReviewSummary()
  const filter: ReviewFilter = tab === 'attention' ? 'pending' : tab
  const { data: groups, error: groupsError } = useReviewGroups(filter, tab === 'attention')

  return (
    <div className="flex flex-col gap-4">
      {/* Cabeçalho */}
      <PageHeader
        title="Revisão"
        description="Confira o que o modelo respondeu, grupo a grupo (as mídias feitas perto uma da outra): aprove o grupo, troque as tags ou rejeite. A decisão fica guardada como rascunho; nenhum arquivo é movido."
      />

      {/* Fotos que ainda esperam resposta */}
      {summary && summary.waiting > 0 && (
        <Alert>
          <AlertTitle>Há fotos sem resposta do modelo</AlertTitle>
          <AlertDescription>
            {formatCount(summary.waiting, 'foto espera', 'fotos esperam')} a resposta e ainda não
            aparece na revisão.
            <Button variant="link" nativeButton={false} render={<Link to="/classification" />}>
              Abrir a Classificação
            </Button>
          </AlertDescription>
        </Alert>
      )}

      {/* Contagens */}
      {summaryError && (
        <Alert variant="destructive">
          <AlertTitle>Não foi possível ler a revisão</AlertTitle>
          <AlertDescription>{summaryError.message}</AlertDescription>
        </Alert>
      )}
      {!summary && !summaryError && <Skeleton className="h-32 w-full" />}
      {summary && (
        <Card>
          <CardHeader>
            <CardTitle>Andamento</CardTitle>
            <CardDescription>
              Entram na revisão as fotos com resposta do modelo para o conteúdo de agora.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-2 text-sm">
            <CountRow
              label="A revisar"
              count={summary.to_review}
              of={summary.answered}
              hint={
                <p>
                  Fotos com resposta que ainda não foram abertas na revisão. Quanto mais perto de 0,
                  mais perto de terminar.
                </p>
              }
            />
            <CountRow
              label="Editadas"
              count={summary.edited}
              of={summary.answered}
              hint={<p>Fotos com as tags trocadas que ainda não foram aprovadas.</p>}
            />
            <CountRow
              label="Aprovadas"
              count={summary.approved}
              of={summary.answered}
              hint={
                <p>
                  Fotos aprovadas, com as tags finais. Exemplo: 40 de 80 (50%) quer dizer que metade
                  das fotos com resposta já está aprovada.
                </p>
              }
            />
            <CountRow
              label="Rejeitadas"
              count={summary.rejected}
              of={summary.answered}
              hint={
                <p>
                  Fotos marcadas como rejeitadas. Nesta etapa é só uma marca: o arquivo não sai do
                  lugar.
                </p>
              }
            />
          </CardContent>
        </Card>
      )}

      {/* Tags sugeridas para vários grupos */}
      {filter === 'pending' && <SuggestedTagsCard />}

      {/* Filtro */}
      <Tabs
        value={tab}
        onValueChange={(value: string) => {
          const chosen = TABS.find((option) => option.value === value)
          if (!chosen) return
          setTab(chosen.value)
          setVisibleGroups(GROUPS_PER_PAGE)
        }}
      >
        <TabsList aria-label="Filtro da revisão">
          {TABS.map((option) => (
            <TabsTrigger key={option.value} value={option.value}>
              {option.value === 'attention' && summary
                ? `${option.label} (${summary.attention_groups})`
                : option.label}
            </TabsTrigger>
          ))}
        </TabsList>
      </Tabs>
      {tab === 'attention' && <p className="text-sm text-muted-foreground">{ATTENTION_NOTE}</p>}

      {/* Grupos */}
      {groupsError && (
        <Alert variant="destructive">
          <AlertTitle>Não foi possível ler os grupos</AlertTitle>
          <AlertDescription>{groupsError.message}</AlertDescription>
        </Alert>
      )}
      {!groups && !groupsError && <Skeleton className="h-40 w-full" />}
      {groups && groups.groups.length === 0 && (
        <p className="text-sm text-muted-foreground">
          {TABS.find((option) => option.value === tab)?.empty}
        </p>
      )}
      {groups?.groups.slice(0, visibleGroups).map((group, index) => (
        <ReviewGroupCard
          key={`${tab}:${group.key}`}
          group={group}
          filter={filter}
          defaultOpen={index === 0}
        />
      ))}
      {groups && groups.groups.length > visibleGroups && (
        <div className="flex flex-wrap items-center gap-3 text-sm text-muted-foreground">
          <span>
            Mostrando {formatProportion(visibleGroups, groups.groups.length)} dos grupos deste
            filtro.
          </span>
          <Button
            variant="outline"
            onClick={() => setVisibleGroups(visibleGroups + GROUPS_PER_PAGE)}
          >
            Mostrar mais grupos
          </Button>
        </div>
      )}
    </div>
  )
}
