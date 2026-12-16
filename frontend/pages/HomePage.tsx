import { StageCard } from '@/features/home/StageCard'
import { useFlow } from '@/shared/api/flow'
import { PageHeader } from '@/shared/components/PageHeader'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Skeleton } from '@/shared/components/ui/skeleton'
import {
  formatCount,
  formatMediaCounts,
  formatNumber,
  formatOtherFiles,
  formatProportion,
} from '@/shared/lib/format'

// Uma linha por etapa do fluxo, na ordem da barra de cima, com a contagem lida do mesmo retorno
// dela; a etapa sem dado mostra o que falta.
export function HomePage() {
  const { data: flow, error } = useFlow()

  return (
    <div className="flex flex-col gap-4">
      {/* Cabeçalho */}
      <PageHeader title="Início" description="Quantas mídias há em cada etapa." />

      {/* Etapas */}
      {error && (
        <Alert variant="destructive">
          <AlertTitle>Não foi possível ler as contagens</AlertTitle>
          <AlertDescription>{error.message}</AlertDescription>
        </Alert>
      )}
      {!flow && !error && <Skeleton className="h-32 w-full" />}
      {flow && (
        <div className="flex flex-col gap-3">
          <StageCard
            title="Entrada"
            count={flow.inbox === 0 ? null : flow.inbox}
            description={
              flow.inbox === 0
                ? 'Falta inventariar: nenhuma foto ou vídeo da pasta de entrada foi lido ainda.'
                : formatMediaCounts(flow.inbox_photos, flow.inbox_videos)
            }
            note={flow.inbox_others > 0 ? formatOtherFiles(flow.inbox_others) : undefined}
            to="/inventory"
          />
          <StageCard
            title="Duplicatas"
            count={flow.duplicates}
            description={
              flow.duplicates === null
                ? 'Falta buscar: a busca de duplicatas ainda não rodou para esta entrada.'
                : `${formatCount(flow.duplicates_exact ?? 0, 'exata', 'exatas')} e ${formatCount(flow.duplicates_perceptual ?? 0, 'perceptual', 'perceptuais')} marcadas`
            }
            to="/duplicates"
          />
          <StageCard
            title="Limpeza"
            count={flow.inbox_photos === 0 ? null : flow.cleanup}
            description={
              flow.inbox_photos === 0
                ? 'Falta inventariar: a Limpeza trabalha sobre as fotos da entrada.'
                : `${formatCount(flow.cleanup, 'foto marcada', 'fotos marcadas')} para descarte, entre ${formatCount(flow.inbox_photos, 'foto', 'fotos')} da entrada`
            }
            to="/cleanup"
          />
          <StageCard
            title="Classificação"
            count={flow.eligible === 0 ? null : flow.answered}
            description={
              flow.eligible === 0
                ? 'Falta inventariar: não há fotos da entrada para classificar.'
                : `${formatNumber(flow.suggestion)} com sugestão, ${formatNumber(flow.new_tag)} com tag nova e ${formatNumber(flow.none_of_these)} "nenhuma destas"`
            }
            note={
              flow.eligible === 0
                ? undefined
                : `${formatProportion(flow.answered, flow.eligible)} das fotos para classificar; ${formatCount(flow.waiting, 'espera', 'esperam')} resposta e ${formatCount(flow.failed, 'falhou', 'falharam')}.`
            }
            to="/classification"
          />
          <StageCard
            title="Revisão"
            count={flow.review_answered === 0 ? null : flow.to_review}
            description={
              flow.review_answered === 0
                ? 'Falta classificar: a revisão começa com as fotos que o modelo já respondeu.'
                : `${formatCount(flow.to_review, 'foto a revisar', 'fotos a revisar')}, com ou sem edição`
            }
            note={
              flow.review_answered === 0
                ? undefined
                : `${formatProportion(flow.ready, flow.review_answered)} das fotos com resposta já decididas.`
            }
            to="/review"
          />
          <StageCard
            title="Aplicar"
            count={flow.ready === 0 ? null : flow.ready}
            description={
              flow.ready === 0
                ? 'Falta revisar: nenhuma foto foi aprovada ou rejeitada ainda.'
                : `${formatNumber(flow.approved)} aprovadas e ${formatNumber(flow.rejected)} rejeitadas, prontas para o acervo`
            }
            to="/apply"
          />
        </div>
      )}
    </div>
  )
}
