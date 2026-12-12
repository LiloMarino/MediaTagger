import type { InventorySummary } from '@/shared/api/inventory'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'
import { formatCount, formatMediaCounts, formatNumber, formatOtherFiles } from '@/shared/lib/format'

import { DuplicatesSummary } from './DuplicatesSummary'

type InventorySummaryCardProps = {
  summary: InventorySummary
}

// As contagens da entrada: fotos e vídeos (as mídias do fluxo), os outros arquivos à parte e o
// que merece atenção.
export function InventorySummaryCard({ summary }: InventorySummaryCardProps) {
  const media = summary.photos + summary.videos

  return (
    <Card>
      <CardHeader>
        <CardTitle>Na entrada: {formatNumber(media)}</CardTitle>
        <CardDescription>
          {media === 0
            ? 'Nenhuma foto ou vídeo inventariado ainda.'
            : formatMediaCounts(summary.photos, summary.videos)}
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-1 text-sm text-muted-foreground">
        {summary.others > 0 && <p>{formatOtherFiles(summary.others)}</p>}
        {summary.failed > 0 && (
          <p>
            {formatCount(summary.failed, 'não pôde', 'não puderam')} ser lido por inteiro (lista
            abaixo).
          </p>
        )}
        {summary.missing > 0 && (
          <p>
            {formatCount(summary.missing, 'registrado sumiu', 'registrados sumiram')} da pasta e
            fica fora da conta.
          </p>
        )}
        {/* Duplicatas */}
        {summary.duplicates && <DuplicatesSummary duplicates={summary.duplicates} />}
      </CardContent>
    </Card>
  )
}
