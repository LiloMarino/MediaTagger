import { useState } from 'react'
import { toast } from 'sonner'

import { useLibraryMode } from '@/shared/api/config'
import {
  type ReviewDecision,
  type ReviewGroup,
  type ReviewTagsResult,
  type ReviewTarget,
  type TagAction,
  useChangeReviewTags,
  useRestoreReviewTags,
  useReviewPhotos,
} from '@/shared/api/review'
import { SectionHeading } from '@/shared/components/SectionHeading'
import { Alert, AlertDescription } from '@/shared/components/ui/alert'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import { Checkbox } from '@/shared/components/ui/checkbox'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/shared/components/ui/dialog'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { formatCount, formatProportion } from '@/shared/lib/format'
import { UNDO_TOAST_MS } from '@/shared/lib/undoToast'

import { GroupDecisionButtons } from './GroupDecisionButtons'
import { AddedTagList, CandidateList, ComplementField } from './GroupEvidence'
import { GroupSuggestedTag } from './GroupSuggestedTag'
import { GroupSuggestion } from './GroupSuggestion'
import { asksComplement, formatCounts, formatSpan, similarReason } from './labels'
import { PhotoGrid } from './PhotoGrid'
import { TagsDialog } from './TagsDialog'
import type { DecisionExtra } from './useGroupDecisions'

const CONFIDENCE_LABELS: Record<NonNullable<ReviewGroup['confidence']>, string> = {
  high: 'alta',
  medium: 'média',
  low: 'baixa',
}

// A escolha das mídias: o grupo inteiro (inclusive as páginas ainda não carregadas) ou uma lista.
type Selection = { whole: boolean; ids: number[] }

const NOTHING_SELECTED: Selection = { whole: false, ids: [] }

type ReviewGroupDialogProps = {
  group: ReviewGroup
  busy: boolean
  onDecide: (decision: ReviewDecision, extra: DecisionExtra) => Promise<void>
  onRevert: () => void
  onClose: () => void
}

// O grupo aberto: as mídias dele com o estado de cada uma, a resposta do modelo, as pistas do
// acervo, a tag sugerida, a troca de tags das mídias escolhidas e as mesmas decisões da grade.
export function ReviewGroupDialog({
  group,
  busy,
  onDecide,
  onRevert,
  onClose,
}: ReviewGroupDialogProps) {
  const [selection, setSelection] = useState<Selection>(NOTHING_SELECTED)
  // A ação de tags aberta: trocar e, sem o digiKam, também acrescentar e tirar.
  const [tagAction, setTagAction] = useState<TagAction | null>(null)
  const withDigikam = useLibraryMode() === 'digikam'
  // O complemento que a pessoa escreve (ou escolhe entre os palpites) para o grupo que o pede.
  const [complement, setComplement] = useState('')
  const photos = useReviewPhotos(group.key, 'all', true)
  const changeTags = useChangeReviewTags()
  const restoreTags = useRestoreReviewTags()

  const loaded = photos.data?.pages.flatMap((page) => page.items) ?? []
  const total = photos.data?.pages[0]?.total ?? 0
  const selectedCount = selection.whole ? total : selection.ids.length
  const selectedTarget: ReviewTarget = selection.whole
    ? { group: group.key, filter: 'all' }
    : { item_ids: selection.ids, filter: 'all' }

  const toggle = (itemId: number, selected: boolean) => {
    const current = selection.whole ? loaded.map((photo) => photo.item_id) : selection.ids
    setSelection({
      whole: false,
      ids: selected ? [...current, itemId] : current.filter((id) => id !== itemId),
    })
  }

  // As tags que as mídias escolhidas têm agora, entre as já carregadas: de onde se tira.
  const selectedTags = [
    ...new Set(
      loaded
        .filter((photo) => selection.whole || selection.ids.includes(photo.item_id))
        .flatMap((photo) => photo.tags),
    ),
  ].sort()

  const confirmTags = (action: TagAction, tags: string[]) =>
    changeTags.mutate(
      { target: selectedTarget, tags, mode: action },
      {
        onSuccess: (result) => {
          setTagAction(null)
          setSelection(NOTHING_SELECTED)
          announceChange(action, result)
        },
      },
    )

  // O aviso da troca de tags, com o "Desfazer" que devolve as mídias ao rascunho de antes. O aviso
  // sobrevive ao diálogo, então o resultado do desfazer também sai por aviso.
  const announceChange = (action: TagAction, result: ReviewTagsResult) => {
    if (result.changed === 0) {
      toast('Nenhuma mídia mudou: as tags já eram essas.')
      return
    }
    const done = { replace: 'trocadas', add: 'acrescentadas', remove: 'tiradas' }[action]
    toast(`Tags ${done} em ${formatCount(result.changed, 'mídia', 'mídias')}`, {
      duration: UNDO_TOAST_MS,
      action: {
        label: 'Desfazer',
        onClick: () =>
          restoreTags.mutateAsync(result.previous).then(
            (restored) =>
              toast(`Tags devolvidas em ${formatCount(restored.changed, 'mídia', 'mídias')}`),
            (error: Error) => toast.error(error.message),
          ),
      },
    })
  }

  const hasResponse =
    group.description ||
    group.failure_reason ||
    group.ideal_tag ||
    group.confidence ||
    group.attention ||
    group.missing ||
    group.added_tags.length > 0

  return (
    <>
      <Dialog open onOpenChange={(open) => !open && onClose()}>
        <DialogContent size="wide" className="max-h-[calc(100dvh-2rem)] overflow-y-auto">
          {/* Cabeçalho do grupo */}
          <DialogHeader>
            <DialogTitle className="flex flex-wrap items-center gap-2">
              {formatSpan(group)}
              <GroupSuggestion group={group} />
              {group.level === 0 && <Badge variant="outline">Fotos parecidas</Badge>}
              {group.level === 1 && <Badge variant="outline">Modelo</Badge>}
              {group.level === 2 && <Badge variant="outline">Modelo maior</Badge>}
              {group.attention && <Badge variant="warning">Precisa de atenção</Badge>}
            </DialogTitle>
            <DialogDescription>{formatCounts(group)}</DialogDescription>
          </DialogHeader>

          {/* Decisões */}
          <GroupDecisionButtons
            group={group}
            disabled={busy}
            onDecide={(decision, tag) =>
              void onDecide(decision, {
                tag,
                newTagName:
                  decision === 'accept' && asksComplement(group)
                    ? complement.trim() || undefined
                    : undefined,
              })
            }
            onRevert={onRevert}
          />

          {/* Resposta do modelo */}
          {hasResponse && (
            <section className="flex flex-col gap-1.5 text-sm">
              <SectionHeading>Resposta do modelo</SectionHeading>
              {group.description && (
                <span className="text-muted-foreground">{group.description}</span>
              )}
              {group.failure_reason && (
                <span className="text-muted-foreground">{group.failure_reason}</span>
              )}
              {group.ideal_tag && (
                <span className="flex flex-wrap items-center gap-1.5 text-muted-foreground">
                  Tag ideal:
                  <Badge variant={group.situation === 'suggested' ? 'suggested' : 'secondary'}>
                    {group.ideal_tag}
                  </Badge>
                </span>
              )}
              {group.confidence && (
                <span className="text-muted-foreground">
                  Confiança: {CONFIDENCE_LABELS[group.confidence]}
                </span>
              )}
              {group.attention && <span className="text-muted-foreground">{group.attention}</span>}
              <AddedTagList addedTags={group.added_tags} />
            </section>
          )}
          {asksComplement(group) && (
            <ComplementField group={group} value={complement} onChange={setComplement} />
          )}

          {/* Pistas do acervo */}
          {(group.candidates.length > 0 || group.level === 0) && (
            <section className="flex flex-col gap-1.5">
              <SectionHeading>Pistas do acervo</SectionHeading>
              {group.level === 0 && (
                <span className="text-sm text-muted-foreground">
                  Sugerida pelas fotos parecidas: {similarReason(group)}
                </span>
              )}
              <CandidateList candidates={group.candidates} />
            </section>
          )}

          {/* Tag sugerida só por este grupo */}
          <GroupSuggestedTag group={group} />

          {/* Mídias do grupo */}
          <section className="flex flex-col gap-3">
            <SectionHeading>Mídias do grupo</SectionHeading>
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <label className="flex items-center gap-1.5">
                <Checkbox
                  checked={selection.whole}
                  onCheckedChange={(checked) =>
                    setSelection(checked ? { whole: true, ids: [] } : NOTHING_SELECTED)
                  }
                />
                Escolher o grupo ({formatCount(total, 'mídia', 'mídias')})
              </label>
              <span className="text-muted-foreground">
                {selectedCount === 0
                  ? 'Nenhuma mídia escolhida.'
                  : `${formatProportion(selectedCount, total)} escolhidas.`}
              </span>
              {selectedCount > 0 && !withDigikam && (
                <>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={busy}
                    onClick={() => setTagAction('add')}
                  >
                    Acrescentar tags
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={busy}
                    onClick={() => setTagAction('remove')}
                  >
                    Tirar tags
                  </Button>
                </>
              )}
              {selectedCount > 0 && (
                <Button
                  size="sm"
                  variant="outline"
                  disabled={busy}
                  onClick={() => setTagAction('replace')}
                >
                  Trocar tags
                </Button>
              )}
            </div>
            {photos.error && (
              <Alert variant="destructive">
                <AlertDescription>{photos.error.message}</AlertDescription>
              </Alert>
            )}
            {photos.isPending && <Skeleton className="h-40 w-full" />}
            {loaded.length > 0 && (
              <PhotoGrid
                photos={loaded}
                isSelected={(itemId) => selection.whole || selection.ids.includes(itemId)}
                onSelectedChange={toggle}
              />
            )}
            {photos.data && (
              <div className="flex flex-wrap items-center gap-3 text-sm text-muted-foreground">
                <span>Mostrando {formatProportion(loaded.length, total)} das mídias do grupo.</span>
                {photos.hasNextPage && (
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={photos.isFetchingNextPage}
                    onClick={() => photos.fetchNextPage()}
                  >
                    Carregar mais
                  </Button>
                )}
              </div>
            )}
          </section>
        </DialogContent>
      </Dialog>
      {/* Troca (ou, sem o digiKam, acréscimo e retirada) das tags das mídias escolhidas */}
      {tagAction && (
        <TagsDialog
          action={tagAction}
          photoCount={selectedCount}
          currentTags={selectedTags}
          pending={changeTags.isPending}
          error={changeTags.error?.message ?? null}
          onConfirm={(tags) => confirmTags(tagAction, tags)}
          onClose={() => {
            setTagAction(null)
            changeTags.reset()
          }}
        />
      )}
    </>
  )
}
