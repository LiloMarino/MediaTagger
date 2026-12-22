import { useLibraryMode } from '@/shared/api/config'
import { type ReviewSummary, useLeaveUntagged, useRevertGroup } from '@/shared/api/review'
import { InfoHint } from '@/shared/components/InfoHint'
import { Alert, AlertDescription } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import { formatCount } from '@/shared/lib/format'

type UnresolvedGroupsAlertProps = {
  summary: ReviewSummary
}

// O aviso dos grupos que o modelo não resolveu, com "Deixar sem tag" e, depois dela, o que mudou e
// o "Desfazer" que devolve os mesmos grupos para a revisão.
export function UnresolvedGroupsAlert({ summary }: UnresolvedGroupsAlertProps) {
  const leave = useLeaveUntagged()
  const mode = useLibraryMode()
  const revert = useRevertGroup()
  const left = leave.data
  const busy = leave.isPending || revert.isPending

  const undo = async () => {
    if (!left) return
    for (const key of left.group_keys) await revert.mutateAsync({ group: key, filter: 'all' })
    leave.reset()
  }

  if (left) {
    return (
      <Alert>
        <AlertDescription>
          {formatCount(left.groups, 'grupo', 'grupos')} (
          {formatCount(left.changed, 'mídia', 'mídias')}) aprovados sem tag.
          <Button variant="link" disabled={busy} onClick={() => void undo()}>
            Desfazer
          </Button>
        </AlertDescription>
      </Alert>
    )
  }

  if (summary.unresolved_groups === 0) return null

  return (
    <Alert variant="warning">
      <AlertDescription className="flex flex-wrap items-center gap-2">
        <span>
          {formatCount(summary.unresolved_groups, 'grupo', 'grupos')} que o modelo não resolveu
          (confiança baixa ou nenhuma destas), com{' '}
          {formatCount(summary.unresolved_media, 'mídia', 'mídias')}.
        </span>
        <InfoHint>
          <p>
            Dá para pedir ao modelo maior em Classificação, ou{' '}
            {mode === 'digikam'
              ? 'deixar os grupos sem tag e rotular no digiKam.'
              : 'escolher as tags do grupo à mão.'}
          </p>
          <p>
            "Deixar sem tag" aprova sem tag as mídias ainda a revisar desses grupos; o aviso
            seguinte permite desfazer.
          </p>
        </InfoHint>
        <Button variant="outline" size="sm" disabled={busy} onClick={() => leave.mutate()}>
          Deixar sem tag
        </Button>
      </AlertDescription>
    </Alert>
  )
}
