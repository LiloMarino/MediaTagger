import { ChevronDownIcon, ChevronRightIcon } from 'lucide-react'
import { useState } from 'react'

import {
  type ReviewAction,
  type ReviewFilter,
  type ReviewGroup,
  type ReviewTarget,
  type TagMode,
  useChangeReviewTags,
  useReviewAction,
  useReviewPhotos,
} from '@/shared/api/review'
import { CalendarNote } from '@/shared/components/CalendarNote'
import { InfoHint } from '@/shared/components/InfoHint'
import { Alert, AlertDescription } from '@/shared/components/ui/alert'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'
import { Checkbox } from '@/shared/components/ui/checkbox'
import { SelectionBar } from '@/shared/components/ui/selection-bar'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { formatCount, formatDateTimeShort, formatProportion } from '@/shared/lib/format'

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
  if (group.outcome === 'failure') return <Badge variant="destructive">Falha do modelo</Badge>
  return <Badge variant="outline">Nenhuma destas</Badge>
}

// Um grupo da revisão: o horário, a resposta do modelo, as contagens, as ações sobre o grupo e,
// aberto, as fotos por página.
export function ReviewGroupCard({ group, filter, defaultOpen }: ReviewGroupCardProps) {
  const [open, setOpen] = useState(defaultOpen)
  const [selection, setSelection] = useState<Selection>(NOTHING_SELECTED)
  const [tagMode, setTagMode] = useState<TagMode | null>(null)
  // A aprovação que espera o nome da tag nova.
  const [namingTarget, setNamingTarget] = useState<ReviewTarget | null>(null)
  const photos = useReviewPhotos(group.key, filter, open)
  const action = useReviewAction()
  const changeTags = useChangeReviewTags()

  const loaded = photos.data?.pages.flatMap((page) => page.items) ?? []
  const total = photos.data?.pages[0]?.total ?? 0
  const selectedCount = selection.whole ? total : selection.ids.length
  const reviewed = group.approved + group.rejected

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

  const approve = (target: ReviewTarget) =>
    needsName(target) ? setNamingTarget(target) : run('approve', target)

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
        onSuccess: () => {
          setTagMode(null)
          setSelection(NOTHING_SELECTED)
        },
      },
    )

  const busy = action.isPending || changeTags.isPending

  return (
    <Card>
      {/* Cabeçalho do grupo */}
      <CardHeader>
        <CardTitle className="flex flex-wrap items-center gap-2">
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
        </CardTitle>
        <CardDescription className="flex flex-col gap-0.5">
          {group.description && <span>{group.description}</span>}
          {group.failure_reason && <span>{group.failure_reason}</span>}
          <CalendarNote calendar={group.calendar} />
          <span className="flex items-center gap-1.5">
            {formatCount(group.total, 'mídia', 'mídias')}; {formatProportion(reviewed, group.total)}{' '}
            revisadas
            <InfoHint>
              <p>
                Mídias aprovadas ou rejeitadas do grupo. Exemplo: 3 de 6 (50%) quer dizer que 3 das
                6 mídias do grupo já têm decisão e 3 ainda esperam. Aberto, o grupo mostra só as
                mídias do filtro escolhido.
              </p>
            </InfoHint>
          </span>
          <span>
            A revisar: {group.to_review}; editadas: {group.edited}; aprovadas: {group.approved};
            rejeitadas: {group.rejected} (de {group.total}).
          </span>
        </CardDescription>
        {filter === 'pending' && (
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
            <div className="flex flex-wrap gap-1.5">
              <Button
                size="sm"
                disabled={selectedCount === 0 || busy}
                onClick={() => approve(selectedTarget)}
              >
                Aprovar
              </Button>
              <Button
                size="sm"
                variant="destructive"
                disabled={selectedCount === 0 || busy}
                onClick={() => run('reject', selectedTarget)}
              >
                Rejeitar
              </Button>
              <Button
                size="sm"
                variant="outline"
                disabled={selectedCount === 0 || busy}
                onClick={() => run('revert', selectedTarget)}
              >
                Voltar para a revisar
              </Button>
              {TAG_ACTIONS.map((tagAction) => (
                <Button
                  key={tagAction.mode}
                  size="sm"
                  variant="outline"
                  disabled={selectedCount === 0 || busy}
                  onClick={() => setTagMode(tagAction.mode)}
                >
                  {tagAction.label}
                </Button>
              ))}
            </div>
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
