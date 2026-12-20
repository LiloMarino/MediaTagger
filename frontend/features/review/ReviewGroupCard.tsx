import { ChevronDownIcon, ChevronRightIcon } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'

import {
  type ReviewAction,
  type ReviewFilter,
  type ReviewGroup,
  type ReviewPhoto,
  type ReviewTagsResult,
  type ReviewTarget,
  type TagMode,
  useChangeReviewTags,
  useRestoreReviewTags,
  useReviewAction,
  useReviewPhotos,
  useSwapGroupTag,
} from '@/shared/api/review'
import { InfoHint } from '@/shared/components/InfoHint'
import { Alert, AlertDescription } from '@/shared/components/ui/alert'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import { Card, CardAction, CardContent, CardHeader, CardTitle } from '@/shared/components/ui/card'
import { Checkbox } from '@/shared/components/ui/checkbox'
import { SelectionBar } from '@/shared/components/ui/selection-bar'
import { Skeleton } from '@/shared/components/ui/skeleton'
import {
  formatCount,
  formatDateTimeShort,
  formatNumber,
  formatProportion,
} from '@/shared/lib/format'
import { UNDO_TOAST_MS } from '@/shared/lib/undoToast'

import { AddedTagList, AlternativeButtons, CandidateList, ComplementField } from './GroupEvidence'
import { GroupSuggestedTag } from './GroupSuggestedTag'
import { NewTagNameDialog } from './NewTagNameDialog'
import { PhotoGrid } from './PhotoGrid'
import { TagsDialog } from './TagsDialog'

type ReviewGroupCardProps = {
  group: ReviewGroup
  filter: ReviewFilter
  defaultOpen: boolean
}

// A escolha das fotos: o grupo inteiro (inclusive as páginas ainda não carregadas) ou uma lista.
type Selection = { whole: boolean; ids: number[] }

const NOTHING_SELECTED: Selection = { whole: false, ids: [] }

const TAG_ACTIONS: { mode: TagMode; label: string }[] = [
  { mode: 'replace', label: 'Trocar tags' },
  { mode: 'add', label: 'Acrescentar tag' },
  { mode: 'remove', label: 'Tirar tag' },
]

// O aviso de cada ação de tag, com o N de fotos que mudaram.
type ToastMessage = (photos: string) => string

const TAG_TOAST: Record<TagMode, ToastMessage> = {
  replace: (photos) => `Tags trocadas em ${photos}`,
  add: (photos) => `Tag acrescentada em ${photos}`,
  remove: (photos) => `Tag tirada de ${photos}`,
}

const SWAP_TOAST: ToastMessage = (photos) => `Tag do grupo trocada em ${photos}`

// Quantas fotos da escolha estão em cada estado.
type StateCounts = Record<ReviewPhoto['state'], number>

// As contagens do grupo no recorte da tela: "A revisar" junta a revisar e editadas.
function groupCounts(group: ReviewGroup, filter: ReviewFilter): StateCounts {
  const none = { to_review: 0, edited: 0, approved: 0, rejected: 0 }
  switch (filter) {
    case 'pending':
      return { ...none, to_review: group.to_review, edited: group.edited }
    case 'approved':
      return { ...none, approved: group.approved }
    case 'rejected':
      return { ...none, rejected: group.rejected }
  }
}

function photoCounts(photos: ReviewPhoto[]): StateCounts {
  const counts = { to_review: 0, edited: 0, approved: 0, rejected: 0 }
  for (const photo of photos) counts[photo.state] += 1
  return counts
}

const TIME = new Intl.DateTimeFormat('pt-BR', { timeStyle: 'short' })

// "10/12/2026 14:00 – 16:30": o fim sem a data quando é no mesmo dia.
function formatSpan(group: ReviewGroup) {
  if (!group.starts_at) return 'Sem data'
  const start = new Date(group.starts_at)
  if (!group.ends_at) return formatDateTimeShort(group.starts_at)
  const end = new Date(group.ends_at)
  return start.toDateString() === end.toDateString()
    ? `${formatDateTimeShort(group.starts_at)} – ${TIME.format(end)}`
    : `${formatDateTimeShort(group.starts_at)} – ${formatDateTimeShort(group.ends_at)}`
}

// O que o modelo respondeu para o grupo inteiro.
function OutcomeBadge({ group }: { group: ReviewGroup }) {
  if (group.outcome === 'tag' && group.tag) return <Badge variant="secondary">{group.tag}</Badge>
  if (group.outcome === 'new' && group.new_tag)
    return (
      <Badge variant="outline">
        Tag nova: {group.new_tag.branch}/{group.new_tag.name}
      </Badge>
    )
  if (group.outcome === 'failure') return <Badge variant="destructive">Falha</Badge>
  return <Badge variant="outline">Nenhuma destas</Badge>
}

// O motivo da tag que as fotos parecidas deram ao grupo, com a contagem do voto.
function similarReason(group: ReviewGroup) {
  return group.candidates.find((candidate) => candidate.tag === group.tag)?.reasons[0]
}

// "6 mídias: 2 a revisar, 1 aprovada": só os estados que o grupo tem.
function formatCounts(group: ReviewGroup) {
  const parts = [
    group.to_review > 0 && `${formatNumber(group.to_review)} a revisar`,
    group.edited > 0 && formatCount(group.edited, 'editada', 'editadas'),
    group.approved > 0 && formatCount(group.approved, 'aprovada', 'aprovadas'),
    group.rejected > 0 && formatCount(group.rejected, 'rejeitada', 'rejeitadas'),
  ].filter(Boolean)
  return `${formatCount(group.total, 'mídia', 'mídias')}: ${parts.join(', ')}`
}

// Um grupo da revisão: o horário, a resposta do modelo, as contagens, as ações sobre o grupo e,
// aberto, as fotos por página.
export function ReviewGroupCard({ group, filter, defaultOpen }: ReviewGroupCardProps) {
  const [open, setOpen] = useState(defaultOpen)
  const [selection, setSelection] = useState<Selection>(NOTHING_SELECTED)
  const [tagMode, setTagMode] = useState<TagMode | null>(null)
  // A aprovação que espera o nome da tag nova.
  const [namingTarget, setNamingTarget] = useState<ReviewTarget | null>(null)
  // O complemento que a pessoa escreve (ou escolhe entre os palpites) para o grupo que o pede.
  const [complement, setComplement] = useState('')
  const photos = useReviewPhotos(group.key, filter, open)
  const action = useReviewAction()
  const changeTags = useChangeReviewTags()
  const restoreTags = useRestoreReviewTags()
  const swapTag = useSwapGroupTag()

  const loaded = photos.data?.pages.flatMap((page) => page.items) ?? []
  const total = photos.data?.pages[0]?.total ?? 0
  const selectedCount = selection.whole ? total : selection.ids.length

  // Os botões da barra seguem o que a escolha tem: o grupo inteiro pelas contagens dele, a lista
  // pelas fotos carregadas.
  const chosenPhotos = loaded.filter((photo) => selection.ids.includes(photo.item_id))
  const counts = selection.whole ? groupCounts(group, filter) : photoCounts(chosenPhotos)
  const canApprove = counts.to_review + counts.edited > 0
  const canReject = counts.to_review + counts.edited + counts.approved > 0
  const canRevert = counts.edited + counts.approved + counts.rejected > 0
  const hasTags = selection.whole || chosenPhotos.some((photo) => photo.tags.length > 0)
  const canTag = (mode: TagMode) => mode !== 'remove' || hasTags

  const selectedTarget: ReviewTarget = selection.whole
    ? { group: group.key, filter }
    : { item_ids: selection.ids, filter }
  const wholeTarget: ReviewTarget = { group: group.key, filter }

  const run = (kind: ReviewAction, target: ReviewTarget, newTagName?: string) =>
    action.mutate(
      { action: kind, target, newTagName },
      {
        onSuccess: () => {
          setSelection(NOTHING_SELECTED)
          setNamingTarget(null)
        },
      },
    )

  // Num grupo de tag nova, aprovar mídia a revisar pede o nome da filha: o grupo inteiro pelo
  // contador, uma escolha pelas mídias já carregadas.
  const needsName = (target: ReviewTarget) =>
    group.outcome === 'new' &&
    (target.group
      ? group.to_review > 0
      : loaded.some(
          (photo) => photo.state === 'to_review' && (target.item_ids ?? []).includes(photo.item_id),
        ))

  const asksComplement = group.kind === 'needs_complement' && group.tag !== null
  const approve = (target: ReviewTarget) =>
    needsName(target)
      ? setNamingTarget(target)
      : run('approve', target, asksComplement ? complement.trim() || undefined : undefined)

  const toggle = (itemId: number, selected: boolean) => {
    const current = selection.whole ? loaded.map((photo) => photo.item_id) : selection.ids
    setSelection({
      whole: false,
      ids: selected ? [...current, itemId] : current.filter((id) => id !== itemId),
    })
  }

  const confirmTags = (mode: TagMode, tags: string[]) =>
    changeTags.mutate(
      { target: selectedTarget, mode, tags },
      {
        onSuccess: (result) => {
          setTagMode(null)
          setSelection(NOTHING_SELECTED)
          announceChange(TAG_TOAST[mode], result)
        },
      },
    )

  const pickAlternative = (tag: string) =>
    swapTag.mutate(
      { target: wholeTarget, tag },
      { onSuccess: (result) => announceChange(SWAP_TOAST, result) },
    )

  // O aviso da ação de tag, com o "Desfazer" que devolve as fotos ao rascunho de antes. O aviso
  // sobrevive ao cartão, então o resultado do desfazer também sai por aviso.
  const announceChange = (message: ToastMessage, result: ReviewTagsResult) => {
    if (result.changed === 0) {
      toast('Nenhuma foto mudou: as tags já eram essas.')
      return
    }
    toast(message(formatCount(result.changed, 'foto', 'fotos')), {
      duration: UNDO_TOAST_MS,
      action: {
        label: 'Desfazer',
        onClick: () =>
          restoreTags.mutateAsync(result.previous).then(
            (restored) =>
              toast(`Tags devolvidas em ${formatCount(restored.changed, 'foto', 'fotos')}`),
            (error: Error) => toast.error(error.message),
          ),
      },
    })
  }

  const busy = action.isPending || changeTags.isPending || swapTag.isPending
  const canSwap =
    filter === 'pending' && group.outcome === 'tag' && group.to_review + group.edited > 0
  const canComplement = asksComplement && filter === 'pending' && group.to_review > 0

  return (
    <Card>
      {/* Cabeçalho do grupo */}
      <CardHeader>
        <CardTitle className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <button
            type="button"
            className="flex items-center gap-1.5 text-left"
            aria-expanded={open}
            onClick={() => setOpen(!open)}
          >
            {open ? (
              <ChevronDownIcon className="size-4" />
            ) : (
              <ChevronRightIcon className="size-4" />
            )}
            {formatSpan(group)}
          </button>
          <OutcomeBadge group={group} />
          {group.level === 0 && (
            <span className="flex items-center gap-0.5">
              <Badge variant="outline">Fotos parecidas</Badge>
              <InfoHint>
                <p>Tag sugerida pelas fotos parecidas da Biblioteca, sem o modelo de visão.</p>
                <p>{similarReason(group)}</p>
              </InfoHint>
            </span>
          )}
          {group.attention && (
            <span className="flex items-center gap-0.5">
              <Badge variant="warning">Precisa de atenção</Badge>
              <InfoHint>
                <p>{group.attention}</p>
              </InfoHint>
            </span>
          )}
          <span className="text-sm font-normal text-muted-foreground">{formatCounts(group)}</span>
        </CardTitle>
        {filter === 'pending' && group.to_review + group.edited > 0 && (
          <CardAction className="flex items-center gap-1.5">
            <Button size="sm" disabled={busy} onClick={() => approve(wholeTarget)}>
              Aprovar o grupo
            </Button>
            <InfoHint>
              <p>
                Aprova as mídias a revisar e as editadas, cada uma com as tags de agora. Mídias
                rejeitadas continuam rejeitadas.
              </p>
            </InfoHint>
          </CardAction>
        )}
      </CardHeader>

      {open && (
        <CardContent className="flex flex-col gap-4">
          {/* De onde veio a tag e o que o modelo disse do grupo */}
          {group.level === 0 && (
            <span className="text-sm text-muted-foreground">
              Sugerida pelas fotos parecidas: {similarReason(group)}
            </span>
          )}
          {(group.description || group.failure_reason) && (
            <div className="flex flex-col gap-0.5 text-sm text-muted-foreground">
              {group.description && <span>{group.description}</span>}
              {group.failure_reason && <span>{group.failure_reason}</span>}
            </div>
          )}
          {group.ideal_tag && (
            <span className="text-sm text-muted-foreground">
              Tag ideal do modelo: {group.ideal_tag}
            </span>
          )}
          <AddedTagList addedTags={group.added_tags} />
          {filter === 'pending' && <GroupSuggestedTag group={group} />}

          {/* Candidatos, complemento e alternativas */}
          <CandidateList candidates={group.candidates} />
          {canComplement && (
            <ComplementField group={group} value={complement} onChange={setComplement} />
          )}
          {canSwap && (
            <AlternativeButtons
              alternatives={group.alternatives}
              disabled={busy}
              onPick={pickAlternative}
            />
          )}
          {swapTag.error && (
            <Alert variant="destructive">
              <AlertDescription>{swapTag.error.message}</AlertDescription>
            </Alert>
          )}
          {action.error && (
            <Alert variant="destructive">
              <AlertDescription>{action.error.message}</AlertDescription>
            </Alert>
          )}
          {action.data && action.data.skipped > 0 && (
            <Alert>
              <AlertDescription>
                {formatCount(
                  action.data.skipped,
                  'mídia rejeitada ficou',
                  'mídias rejeitadas ficaram',
                )}{' '}
                como estava: use "Voltar para a revisar" antes de aprovar ou mudar as tags.
              </AlertDescription>
            </Alert>
          )}

          {/* Escolha e ações em lote */}
          <SelectionBar className="flex flex-wrap items-center gap-2">
            <label className="flex items-center gap-1.5">
              <Checkbox
                checked={selection.whole}
                onCheckedChange={(checked) =>
                  setSelection(checked ? { whole: true, ids: [] } : NOTHING_SELECTED)
                }
              />
              Escolher o grupo ({formatCount(total, 'mídia', 'mídias')} neste filtro)
            </label>
            <span className="text-muted-foreground">
              {selectedCount === 0
                ? 'Nenhuma mídia escolhida.'
                : `${formatProportion(selectedCount, total)} escolhidas.`}
            </span>
            {selectedCount > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {canApprove && (
                  <Button size="sm" disabled={busy} onClick={() => approve(selectedTarget)}>
                    Aprovar
                  </Button>
                )}
                {canReject && (
                  <Button
                    size="sm"
                    variant="destructive"
                    disabled={busy}
                    onClick={() => run('reject', selectedTarget)}
                  >
                    Rejeitar
                  </Button>
                )}
                {canRevert && (
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={busy}
                    onClick={() => run('revert', selectedTarget)}
                  >
                    Voltar para a revisar
                  </Button>
                )}
                {TAG_ACTIONS.filter((tagAction) => canTag(tagAction.mode)).map((tagAction) => (
                  <Button
                    key={tagAction.mode}
                    size="sm"
                    variant="outline"
                    disabled={busy}
                    onClick={() => setTagMode(tagAction.mode)}
                  >
                    {tagAction.label}
                  </Button>
                ))}
              </div>
            )}
          </SelectionBar>

          {/* Fotos do grupo */}
          {photos.error && (
            <Alert variant="destructive">
              <AlertDescription>{photos.error.message}</AlertDescription>
            </Alert>
          )}
          {photos.isPending && <Skeleton className="h-40 w-full" />}
          {photos.data && loaded.length === 0 && (
            <p className="text-sm text-muted-foreground">Nenhuma mídia neste filtro.</p>
          )}
          {loaded.length > 0 && (
            <PhotoGrid
              photos={loaded}
              isSelected={(itemId) => selection.whole || selection.ids.includes(itemId)}
              onSelectedChange={toggle}
            />
          )}
          {photos.data && (
            <div className="flex flex-wrap items-center gap-3 text-sm text-muted-foreground">
              <span>
                Mostrando {formatProportion(loaded.length, total)} das mídias deste filtro.
              </span>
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
        </CardContent>
      )}

      {/* Nome da tag nova */}
      {namingTarget !== null && group.new_tag && (
        <NewTagNameDialog
          branch={group.new_tag.branch}
          suggestedName={group.new_tag.name}
          pending={action.isPending}
          error={action.error?.message ?? null}
          onConfirm={(name) => run('approve', namingTarget, name)}
          onClose={() => {
            setNamingTarget(null)
            action.reset()
          }}
        />
      )}

      {/* Escolha das tags da ação */}
      {tagMode !== null && (
        <TagsDialog
          mode={tagMode}
          target={selectedTarget}
          photoCount={selectedCount}
          pending={changeTags.isPending}
          error={changeTags.error?.message ?? null}
          onConfirm={(tags) => confirmTags(tagMode, tags)}
          onClose={() => {
            setTagMode(null)
            changeTags.reset()
          }}
        />
      )}
    </Card>
  )
}
