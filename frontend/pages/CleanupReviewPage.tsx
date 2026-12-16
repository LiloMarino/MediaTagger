import { ArrowLeftIcon } from 'lucide-react'
import { Link, useSearchParams } from 'react-router'

import { useCleanupQueue, useCleanupSummary } from '@/features/cleanup/api'
import { parseTab, TAB_LABELS } from '@/features/cleanup/labels'
import { PhotoReview } from '@/features/cleanup/PhotoReview'
import { useConfig } from '@/shared/api/config'
import { useCurrentJob } from '@/shared/api/jobs'
import { EmptyCard } from '@/shared/components/EmptyCard'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import { Skeleton } from '@/shared/components/ui/skeleton'

// A revisão uma a uma das fotos de uma aba da Limpeza, em página própria: a aba vem do endereço
// e a fila fica como estava ao abrir.
export function CleanupReviewPage() {
  const [params] = useSearchParams()
  const tab = parseTab(params.get('state'))
  const gridPath = tab === 'all' ? '/cleanup' : `/cleanup?state=${tab}`
  const queue = useCleanupQueue(tab)
  const { data: config } = useConfig()
  const { data: summary } = useCleanupSummary()
  const { data: job } = useCurrentJob()

  if (queue.isError && !queue.data) {
    return (
      <Alert variant="destructive">
        <AlertTitle>As fotos não carregaram</AlertTitle>
        <AlertDescription>
          {queue.error.message}
          <Button variant="outline" size="sm" onClick={() => void queue.refetch()}>
            Tentar de novo
          </Button>
        </AlertDescription>
      </Alert>
    )
  }

  if (!queue.data || !config || !summary) {
    return <Skeleton className="h-[min(58vh,640px)] w-full" />
  }

  const total = queue.data.pages[0]?.total_photos ?? 0
  if (total === 0) {
    return (
      <EmptyCard
        title="Nada para revisar"
        actions={
          <Button variant="outline" nativeButton={false} render={<Link to={gridPath} />}>
            <ArrowLeftIcon aria-hidden />
            Voltar à grade
          </Button>
        }
      >
        Nenhuma foto em “{TAB_LABELS[tab]}” agora.
      </EmptyCard>
    )
  }

  return (
    <PhotoReview
      tab={tab}
      photos={queue.data.pages.flatMap((page) => page.days.flatMap((day) => day.photos))}
      total={total}
      hasMore={queue.hasNextPage}
      loadingMore={queue.isFetchingNextPage}
      loadMoreFailed={queue.isFetchNextPageError}
      onLoadMore={() => void queue.fetchNextPage()}
      blurLimit={config.config.cleanup.blur_limit}
      minSide={config.config.cleanup.min_side}
      marked={summary.marked}
      busy={!!job}
    />
  )
}
