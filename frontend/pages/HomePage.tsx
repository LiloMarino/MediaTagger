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

// A contagem de mídias por etapa do fluxo, lida do mesmo retorno que a barra de cima usa.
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
            title="Inventariadas"
            count={flow.inbox}
            description={formatMediaCounts(flow.inbox_photos, flow.inbox_videos)}
            note={flow.inbox_others > 0 ? formatOtherFiles(flow.inbox_others) : undefined}
            to="/inventory"
          />
          <StageCard
            title="Duplicatas marcadas"
            count={flow.duplicates}
            description={
              flow.duplicates === null
                ? 'Falta buscar: a busca de duplicatas ainda não rodou para esta entrada.'
                : `${formatCount(flow.duplicates_exact ?? 0, 'exata', 'exatas')} e ${formatCount(flow.duplicates_perceptual ?? 0, 'perceptual', 'perceptuais')}`
            }
            to="/duplicates"
          />
          {flow.eligible > 0 && (
            <StageCard
              title="Classificadas"
              count={flow.answered}
              description={`${formatNumber(flow.suggestion)} com sugestão, ${formatNumber(flow.new_tag)} com tag nova e ${formatNumber(flow.none_of_these)} "nenhuma destas"`}
              note={`${formatProportion(flow.answered, flow.eligible)} das fotos para classificar; ${formatCount(flow.waiting, 'espera', 'esperam')} resposta e ${formatCount(flow.failed, 'falhou', 'falharam')}.`}
              to="/classification"
            />
          )}
          {flow.review_answered > 0 && (
            <StageCard
              title="Revisadas"
              count={flow.ready}
              description={`${formatNumber(flow.approved)} aprovadas e ${formatNumber(flow.rejected)} rejeitadas`}
              note={`${formatProportion(flow.ready, flow.review_answered)} das fotos com resposta; ${formatCount(flow.to_review, 'espera', 'esperam')} a revisão.`}
              to="/review"
            />
          )}
        </div>
      )}
    </div>
  )
}
