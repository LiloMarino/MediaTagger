import { StageCard } from '@/features/home/StageCard'
import { useClassificationSummary } from '@/shared/api/classification'
import { useInventorySummary } from '@/shared/api/inventory'
import { useReviewSummary } from '@/shared/api/review'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Skeleton } from '@/shared/components/ui/skeleton'
import {
  formatCount,
  formatMediaCounts,
  formatNumber,
  formatOtherFiles,
  formatProportion,
} from '@/shared/lib/format'

// A contagem de mídias por etapa do fluxo; cada etapa entra aqui quando a tela dela existe.
export function HomePage() {
  const { data: inventory, error } = useInventorySummary()
  const { data: classification } = useClassificationSummary()
  const { data: review } = useReviewSummary()
  const duplicates = inventory?.duplicates
  const exact = duplicates ? duplicates.exact_in_library + duplicates.exact_in_inbox : 0
  const answered = classification ? classification.suggestion + classification.none_of_these : 0

  return (
    <div className="flex flex-col gap-4">
      {/* Cabeçalho */}
      <div className="flex flex-col gap-1">
        <h1 className="font-heading text-xl font-semibold">Início</h1>
        <p className="text-sm text-muted-foreground">Quantas mídias há em cada etapa.</p>
      </div>

      {/* Etapas */}
      {error && (
        <Alert variant="destructive">
          <AlertTitle>Não foi possível ler o inventário</AlertTitle>
          <AlertDescription>{error.message}</AlertDescription>
        </Alert>
      )}
      {!inventory && !error && <Skeleton className="h-32 w-full" />}
      {inventory && (
        <StageCard
          title="Inventariadas"
          count={inventory.photos + inventory.videos}
          description={formatMediaCounts(inventory.photos, inventory.videos)}
          note={inventory.others > 0 ? formatOtherFiles(inventory.others) : undefined}
          to="/inventory"
        />
      )}
      {duplicates && (
        <StageCard
          title="Duplicatas marcadas"
          count={exact + duplicates.perceptual}
          description={`${formatCount(exact, 'exata', 'exatas')} e ${formatCount(duplicates.perceptual, 'perceptual', 'perceptuais')}`}
          to="/duplicates"
        />
      )}
      {classification && classification.eligible > 0 && (
        <StageCard
          title="Classificadas"
          count={answered}
          description={`${formatNumber(classification.suggestion)} com sugestão e ${formatNumber(classification.none_of_these)} "nenhuma destas"`}
          note={`${formatProportion(answered, classification.eligible)} das fotos para classificar; ${formatCount(classification.waiting, 'espera', 'esperam')} resposta e ${formatCount(classification.failed, 'falhou', 'falharam')}.`}
          to="/classification"
        />
      )}
      {review && review.answered > 0 && (
        <StageCard
          title="Revisadas"
          count={review.approved + review.rejected}
          description={`${formatNumber(review.approved)} aprovadas e ${formatNumber(review.rejected)} rejeitadas`}
          note={`${formatProportion(review.approved + review.rejected, review.answered)} das fotos com resposta; ${formatCount(review.to_review + review.edited, 'espera', 'esperam')} a revisão.`}
          to="/review"
        />
      )}
    </div>
  )
}
