import { PlayIcon } from 'lucide-react'
import { Link } from 'react-router'

import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import { Tabs, TabsList, TabsTrigger } from '@/shared/components/ui/tabs'
import { formatNumber } from '@/shared/lib/format'

import type { CleanupStateFilter, CleanupSummary } from './api'
import { parseTab, TAB_LABELS, TABS } from './labels'

type CleanupTabsProps = {
  value: CleanupStateFilter
  summary: CleanupSummary
  onChange: (tab: CleanupStateFilter) => void
}

// Quantas fotos a aba tem: "Todas" é o total da entrada, e cada estado tem o próprio campo.
function tabCount(summary: CleanupSummary, tab: CleanupStateFilter) {
  return tab === 'all' ? summary.photos : summary[tab]
}

// As abas por estado em cima da grade, cada uma com a contagem, e o botão que abre a revisão uma
// a uma da aba escolhida.
export function CleanupTabs({ value, summary, onChange }: CleanupTabsProps) {
  const count = tabCount(summary, value)

  return (
    <div className="flex items-end gap-3">
      <Tabs
        className="min-w-0 flex-1"
        value={value}
        onValueChange={(next: string) => onChange(parseTab(next))}
      >
        <TabsList aria-label="Filtro por decisão">
          {TABS.map((tab) => (
            <TabsTrigger key={tab} value={tab} className="gap-2">
              {TAB_LABELS[tab]}
              <Badge variant="secondary">{formatNumber(tabCount(summary, tab))}</Badge>
            </TabsTrigger>
          ))}
        </TabsList>
      </Tabs>
      {count === 0 ? (
        <Button className="mb-1" disabled>
          <PlayIcon aria-hidden />
          Revisar uma a uma (0)
        </Button>
      ) : (
        <Button
          className="mb-1"
          nativeButton={false}
          render={<Link to={`/cleanup/review?state=${value}`} />}
        >
          <PlayIcon aria-hidden />
          Revisar uma a uma ({formatNumber(count)})
        </Button>
      )}
    </div>
  )
}
