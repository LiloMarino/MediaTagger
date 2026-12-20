import type { ReviewSituation, ReviewSituationCounts } from '@/shared/api/review'
import { Badge } from '@/shared/components/ui/badge'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/shared/components/ui/select'
import { Tabs, TabsList, TabsTrigger } from '@/shared/components/ui/tabs'
import { formatNumber } from '@/shared/lib/format'

import {
  parseSituation,
  parseView,
  type ReviewView,
  SITUATION_LABELS,
  SITUATIONS,
  VIEW_LABELS,
  VIEWS,
} from './labels'

const VIEW_OPTIONS = VIEWS.map((view) => ({ value: view, label: VIEW_LABELS[view] }))

type ReviewTabsProps = {
  situation: ReviewSituation
  // Sem as contagens (a primeira leitura ainda não chegou), as abas saem sem número.
  counts: ReviewSituationCounts | undefined
  view: ReviewView
  onSituationChange: (situation: ReviewSituation) => void
  onViewChange: (view: ReviewView) => void
}

// As abas por situação do grupo, cada uma com a contagem de grupos, e a escolha da visão da grade.
export function ReviewTabs({
  situation,
  counts,
  view,
  onSituationChange,
  onViewChange,
}: ReviewTabsProps) {
  return (
    <div className="flex items-end gap-3">
      <Tabs
        className="min-w-0 flex-1"
        value={situation}
        onValueChange={(next: string) => onSituationChange(parseSituation(next))}
      >
        <TabsList aria-label="Situação dos grupos">
          {SITUATIONS.map((tab) => (
            <TabsTrigger key={tab} value={tab} className="gap-2">
              {SITUATION_LABELS[tab]}
              {counts && <Badge variant="secondary">{formatNumber(counts[tab])}</Badge>}
            </TabsTrigger>
          ))}
        </TabsList>
      </Tabs>
      <Select
        items={VIEW_OPTIONS}
        value={view}
        onValueChange={(chosen) => chosen !== null && onViewChange(parseView(chosen))}
      >
        <SelectTrigger className="mb-1" aria-label="Visão da grade">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {VIEW_OPTIONS.map((option) => (
            <SelectItem key={option.value} value={option.value}>
              {option.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  )
}
