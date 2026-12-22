import { Link, useSearchParams } from 'react-router'

import { parseSituation, parseView, situationNote } from '@/features/review/labels'
import { ReviewGrid } from '@/features/review/ReviewGrid'
import { ReviewTabs } from '@/features/review/ReviewTabs'
import { SuggestedTagsCard } from '@/features/review/SuggestedTagsCard'
import { UnresolvedGroupsAlert } from '@/features/review/UnresolvedGroupsAlert'
import { useLibraryMode } from '@/shared/api/config'
import { useReviewGroups, useReviewSummary } from '@/shared/api/review'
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
import { formatCount } from '@/shared/lib/format'

export function ReviewPage() {
  const [params, setParams] = useSearchParams()
  const situation = parseSituation(params.get('situation'))
  const view = parseView(params.get('view'))
  const mode = useLibraryMode()
  const { data: summary, error: summaryError } = useReviewSummary()
  const { data: groups, error: groupsError } = useReviewGroups(situation)

  // O endereço guarda só o que foge do padrão: a aba "Modelo" e a visão "Por data".
  const updateParams = (next: { situation?: string; view?: string }) => {
    const merged = { situation, view, ...next }
    setParams(
      {
        ...(merged.situation === 'model' ? {} : { situation: merged.situation }),
        ...(merged.view === 'date' ? {} : { view: merged.view }),
      },
      { replace: true },
    )
  }

  return (
    <div className="flex flex-col gap-4">
      {/* Cabeçalho */}
      <PageHeader
        title="Revisão"
        description="Confira o que o modelo respondeu, grupo a grupo (as mídias feitas perto uma da outra): aceite a sugestão, troque pela alternativa ou deixe sem tag. A decisão fica guardada como rascunho; nenhum arquivo é movido."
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
      {!summary && !summaryError && <Skeleton className="h-28 w-full" />}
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
                  Fotos com resposta que ainda não foram decididas. Quanto mais perto de 0, mais
                  perto de terminar.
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
          </CardContent>
        </Card>
      )}

      {/* Grupos que o modelo não resolveu */}
      {summary && <UnresolvedGroupsAlert summary={summary} />}

      {/* Abas por situação e visão da grade */}
      <ReviewTabs
        situation={situation}
        counts={groups?.counts}
        view={view}
        onSituationChange={(next) => updateParams({ situation: next })}
        onViewChange={(next) => updateParams({ view: next })}
      />
      <p className="text-sm text-muted-foreground">{situationNote(situation, mode)}</p>

      {/* Tags sugeridas para vários grupos */}
      {situation === 'suggested' && <SuggestedTagsCard />}

      {/* Grupos */}
      {groupsError && (
        <Alert variant="destructive">
          <AlertTitle>Não foi possível ler os grupos</AlertTitle>
          <AlertDescription>{groupsError.message}</AlertDescription>
        </Alert>
      )}
      {!groups && !groupsError && <Skeleton className="h-40 w-full" />}
      {groups && (
        <ReviewGrid
          key={`${situation}:${view}`}
          groups={groups.groups}
          situation={situation}
          view={view}
        />
      )}
    </div>
  )
}
