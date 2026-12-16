import { ArrowLeftIcon, TrashIcon } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'

import type { JobInfo } from '@/shared/api/jobs'
import { EmptyCard } from '@/shared/components/EmptyCard'
import { Button } from '@/shared/components/ui/button'
import { formatCount, formatNumber } from '@/shared/lib/format'

import type { CleanupStateFilter } from './api'
import { DiscardDialog } from './DiscardDialog'
import { TAB_SUBJECTS } from './labels'

type ReviewFinishedProps = {
  tab: CleanupStateFilter
  total: number
  discarded: number
  kept: number
  skipped: number
  // Quantas fotos o descarte manda para a Lixeira: as descartadas por quem usa e as automáticas.
  marked: number
  // Outra tarefa em curso: descartar espera ela terminar.
  busy: boolean
  gridPath: string
  onDiscarded: (queueId: JobInfo['queue_id']) => void
  onSeeAuto: () => void
}

// O fim da fila: o resumo do que foi decidido e os caminhos para a grade e para a Lixeira.
export function ReviewFinished({
  tab,
  total,
  discarded,
  kept,
  skipped,
  marked,
  busy,
  gridPath,
  onDiscarded,
  onSeeAuto,
}: ReviewFinishedProps) {
  const [discarding, setDiscarding] = useState(false)
  const [singular, plural] = TAB_SUBJECTS[tab]

  return (
    <>
      <EmptyCard
        title={`Você passou ${total === 1 ? 'pela' : 'pelas'} ${formatCount(total, singular, plural)}`}
        actions={
          <>
            <Button variant="outline" nativeButton={false} render={<Link to={gridPath} />}>
              <ArrowLeftIcon aria-hidden />
              Voltar à grade
            </Button>
            {marked > 0 && (
              <Button disabled={busy} onClick={() => setDiscarding(true)}>
                <TrashIcon aria-hidden />
                Mandar {formatNumber(marked)} para a Lixeira
              </Button>
            )}
          </>
        }
      >
        {formatCount(discarded, 'descartada', 'descartadas')},{' '}
        {formatCount(kept, 'mantida', 'mantidas')} e {formatCount(skipped, 'pulada', 'puladas')}.{' '}
        {marked > 0 &&
          `Vão para a Lixeira ${formatCount(marked, 'foto', 'fotos')} (as que você descartou e as sugeridas que ficaram) quando você mandar; até lá dá para mudar de ideia na grade.`}
      </EmptyCard>
      <DiscardDialog
        open={discarding}
        onOpenChange={setDiscarding}
        onDone={onDiscarded}
        onSeeAuto={onSeeAuto}
      />
    </>
  )
}
