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
import { InfoHint } from '@/shared/components/InfoHint'
import { Alert, AlertDescription } from '@/shared/components/ui/alert'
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

import { EventHeader } from './EventHeader'
import { PhotoGrid } from './PhotoGrid'
import { TagsDialog } from './TagsDialog'

type ReviewGroupCardProps = {
  group: ReviewGroup
  filter: ReviewFilter
  branch: string | null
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

function groupTitle(group: ReviewGroup) {
  if (group.event) return `Evento de ${formatDateTimeShort(group.event.starts_at)}`
  if (group.kind === 'none_of_these') return 'Nenhuma destas'
  if (group.kind === 'failure') return 'Falhas'
  return group.tag ?? ''
}

const GROUP_DESCRIPTION: Partial<Record<ReviewGroup['kind'], string>> = {
  tag: 'Fotos fora de eventos que o modelo sugeriu com esta tag.',
  none_of_these:
    'O modelo respondeu que nenhuma tag da lista serve. Aprove sem tags ou escolha as tags.',
  failure: 'A resposta do modelo falhou. Aprove sem tags ou escolha as tags.',
}

// Um grupo da revisão: as contagens, as ações sobre o grupo e, aberto, as fotos por página.
export function ReviewGroupCard({ group, filter, branch, defaultOpen }: ReviewGroupCardProps) {
  const [open, setOpen] = useState(defaultOpen)
  const [selection, setSelection] = useState<Selection>(NOTHING_SELECTED)
  const [tagMode, setTagMode] = useState<TagMode | null>(null)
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

  const run = (kind: ReviewAction, target: ReviewTarget) =>
    action.mutate({ action: kind, target }, { onSuccess: () => setSelection(NOTHING_SELECTED) })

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
        <CardTitle>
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
            {groupTitle(group)}
          </button>
        </CardTitle>
        <CardDescription className="flex flex-col gap-0.5">
          {GROUP_DESCRIPTION[group.kind] && <span>{GROUP_DESCRIPTION[group.kind]}</span>}
          <span className="flex items-center gap-1.5">
            {formatCount(group.total, 'foto', 'fotos')}; {formatProportion(reviewed, group.total)}{' '}
            revisadas
            <InfoHint>
              <p>
                Fotos aprovadas ou rejeitadas do grupo. Exemplo: 3 de 6 (50%) quer dizer que 3 das 6
                fotos do grupo já têm decisão e 3 ainda esperam. Aberta, a lista mostra só as fotos
                do filtro escolhido.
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
            <Button size="sm" disabled={busy} onClick={() => run('approve', wholeTarget)}>
              Aprovar o grupo inteiro
            </Button>
            {group.event && (
              <InfoHint>
                <p>
                  Aprova as fotos a revisar e as editadas, cada uma com as tags de agora. Se o tipo
                  sugerido do evento ainda não foi decidido, ele também é aprovado. Fotos rejeitadas
                  continuam rejeitadas.
                </p>
              </InfoHint>
            )}
          </CardAction>
        )}
      </CardHeader>

      {open && (
        <CardContent className="flex flex-col gap-4">
          {/* Evento do grupo */}
          {group.event && <EventHeader event={group.event} branch={branch} />}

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
                  'foto rejeitada ficou',
                  'fotos rejeitadas ficaram',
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
              Escolher o grupo ({formatCount(total, 'foto', 'fotos')} neste filtro)
            </label>
            <span className="text-muted-foreground">
              {selectedCount === 0
                ? 'Nenhuma foto escolhida.'
                : `${formatProportion(selectedCount, total)} escolhidas.`}
            </span>
            <div className="flex flex-wrap gap-1.5">
              <Button
                size="sm"
                disabled={selectedCount === 0 || busy}
                onClick={() => run('approve', selectedTarget)}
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
            <p className="text-sm text-muted-foreground">Nenhuma foto neste filtro.</p>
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
                Mostrando {formatProportion(loaded.length, total)} das fotos deste filtro.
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
