import { MinusIcon, PlusIcon } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'

import { InfoHint } from '@/shared/components/InfoHint'
import { Alert, AlertDescription } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import { SelectionBar } from '@/shared/components/ui/selection-bar'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Spinner } from '@/shared/components/ui/spinner'
import { useSentinel } from '@/shared/hooks/useSentinel'
import { formatCount, formatNumber } from '@/shared/lib/format'
import { UNDO_TOAST_MS } from '@/shared/lib/undoToast'

import {
  type DuplicateMovePreview,
  useChangeReference,
  useDuplicateGroups,
  useKeepDuplicates,
  useRestoreDuplicates,
} from './api'
import { CompareDialog } from './CompareDialog'
import { DuplicateGroupCard } from './DuplicateGroupCard'
import { SCALE } from './similarityScale'

type DuplicatesListProps = {
  preview: DuplicateMovePreview
  onMove: (itemIds: number[], onDone: () => void) => void
  // A execução pedida ainda está sendo enviada ou rodando.
  moving: boolean
  // A tarefa em andamento ("a busca"), que trava as ações que mudam os grupos; vazio sem tarefa.
  blockedBy: string | null
}

// A cópia que a pessoa abriu na comparação: o grupo e o caminho dela, que a identifica em qualquer busca.
type Comparing = { groupKey: string; memberPath: string }

// O corte de partida marca só as idênticas.
const IDENTICAL_CUT = 100

// Os grupos em lista, com a seleção por cópia. A seleção vale para a prévia inteira, inclusive os
// grupos de páginas ainda não carregadas: o corte marca toda cópia com semelhança a partir dele
// (ou nenhuma, depois de "Desmarcar tudo"), e cada cópia que a pessoa liga ou desliga entra como
// exceção.
export function DuplicatesList({ preview, onMove, moving, blockedBy }: DuplicatesListProps) {
  const locked = blockedBy !== null
  const groups = useDuplicateGroups(true)
  const changeReference = useChangeReference()
  const keepDuplicates = useKeepDuplicates()
  const restoreDuplicates = useRestoreDuplicates()
  const [cut, setCut] = useState(IDENTICAL_CUT)
  const [marking, setMarking] = useState(true)
  const [overrides, setOverrides] = useState<Record<number, boolean>>({})
  const [comparing, setComparing] = useState<Comparing | null>(null)

  const loaded = groups.data?.pages.flatMap((page) => page.groups) ?? []
  const total = groups.data?.pages[0]?.total ?? 0
  const loadMore = useSentinel(
    () => void groups.fetchNextPage(),
    Boolean(groups.hasNextPage) && !groups.isFetchingNextPage && !groups.isFetchNextPageError,
  )

  const similarityOf = new Map(preview.items.map((item) => [item.item_id, item.similarity]))
  const isSelected = (itemId: number) =>
    overrides[itemId] ?? (marking && (similarityOf.get(itemId) ?? 0) >= cut)
  const selectedIds = preview.items
    .filter((item) => isSelected(item.item_id))
    .map((item) => item.item_id)

  // Os cortes que a prévia de agora distingue: do 100% até a menor semelhança entre as cópias.
  const lowest = Math.min(IDENTICAL_CUT, ...preview.items.map((item) => item.similarity))
  const cuts = SCALE.filter((position) => position >= lowest).toReversed()
  const cutIndex = Math.max(0, cuts.indexOf(cut))

  const select = (itemId: number, selected: boolean) =>
    setOverrides((current) => ({ ...current, [itemId]: selected }))

  const stepCut = (step: number) => {
    setCut(cuts[Math.min(Math.max(cutIndex + step, 0), cuts.length - 1)] ?? IDENTICAL_CUT)
    setMarking(true)
    setOverrides({})
  }

  const clear = () => {
    setMarking(false)
    setOverrides({})
  }

  // "Manter as duas" decide que as cópias não são duplicata. O aviso sobrevive à lista, então o
  // resultado do "Desfazer" também sai por aviso.
  const keep = (itemIds: number[]) =>
    keepDuplicates.mutate(
      { item_ids: itemIds },
      {
        onSuccess: () =>
          toast(`${formatCount(itemIds.length, 'cópia mantida', 'cópias mantidas')}`, {
            duration: UNDO_TOAST_MS,
            action: {
              label: 'Desfazer',
              onClick: () =>
                restoreDuplicates.mutateAsync({ item_ids: itemIds }).then(
                  () =>
                    toast(
                      `${formatCount(itemIds.length, 'cópia voltou', 'cópias voltaram')} ao grupo.`,
                    ),
                  (error: Error) => toast.error(error.message),
                ),
            },
          }),
      },
    )

  const reset = () => {
    setCut(IDENTICAL_CUT)
    setMarking(true)
    setOverrides({})
  }

  // A comparação aberta, resolvida contra os grupos carregados; some quando a cópia sai do grupo.
  const openGroup = loaded.find((group) => group.key === comparing?.groupKey)
  const comparable = (openGroup?.members ?? []).filter(
    (member) => member.role === 'copy' && member.match === 'similar',
  )
  const openIndex = comparable.findIndex((member) => member.path === comparing?.memberPath)
  const openCopy = comparable[openIndex] ?? null
  const openReference = openGroup?.members.find((member) => member.role === 'reference')
  const stepCompare = (step: number) => {
    const next = comparable[openIndex + step]
    if (openGroup && next) setComparing({ groupKey: openGroup.key, memberPath: next.path })
  }

  return (
    <div className="flex flex-col gap-4">
      {/* Motivo dos botões travados */}
      {blockedBy && (
        <p className="text-sm text-muted-foreground">
          Manter, tirar e trocar a referência esperam {blockedBy} terminar.
        </p>
      )}

      {/* Barra de ação */}
      <SelectionBar placement="sticky" className="flex flex-wrap items-center gap-2">
        <span>
          {formatNumber(selectedIds.length)} de{' '}
          {formatCount(preview.items.length, 'cópia', 'cópias')} marcadas
        </span>
        <div className="flex items-center gap-2">
          <span className="text-muted-foreground">Marcar a partir de</span>
          <div className="flex items-center gap-1" role="group" aria-label="Corte de semelhança">
            <Button
              variant="outline"
              size="icon-sm"
              aria-label="Cortar numa semelhança menor"
              disabled={cutIndex >= cuts.length - 1}
              onClick={() => stepCut(1)}
            >
              <MinusIcon />
            </Button>
            <span className="min-w-10 text-center font-semibold tabular-nums" aria-live="polite">
              {cut}%
            </span>
            <Button
              variant="outline"
              size="icon-sm"
              aria-label="Cortar numa semelhança maior"
              disabled={cutIndex <= 0}
              onClick={() => stepCut(-1)}
            >
              <PlusIcon />
            </Button>
          </div>
          <Button variant="outline" size="sm" onClick={clear}>
            Desmarcar tudo
          </Button>
        </div>
        <div className="ml-auto flex flex-wrap gap-1.5">
          <Button
            variant="outline"
            size="sm"
            disabled={selectedIds.length === 0 || keepDuplicates.isPending || locked}
            onClick={() => keep(selectedIds)}
          >
            Manter as marcadas ({formatNumber(selectedIds.length)})
          </Button>
          <Button
            size="sm"
            disabled={selectedIds.length === 0 || moving || locked}
            onClick={() => onMove(selectedIds, reset)}
          >
            {moving && <Spinner />}
            Tirar {formatCount(selectedIds.length, 'cópia', 'cópias')}
          </Button>
        </div>
      </SelectionBar>

      {/* Como ler a lista */}
      <div className="flex items-start gap-1.5 text-sm text-muted-foreground">
        <p>Clique numa cópia para marcar; as marcadas vão para a Lixeira.</p>
        <InfoHint>
          <p>
            As marcadas vão para a Lixeira com o caminho que têm na entrada; a referência de cada
            grupo fica. A cópia desmarcada continua no grupo, por decidir, e fica fora da
            classificação e da limpeza até ser tirada ou mantida. Manter as marcadas diz que a cópia
            não é duplicata: ela sai do grupo e segue o fluxo comum, da classificação em diante.
          </p>
          <p>
            Idêntica: o mesmo conteúdo (os pixels da foto ou os pacotes do vídeo), mesmo com outro
            nome ou outros metadados. Vale 100%.
          </p>
          <p>
            Parecida: a mesma foto recomprimida ou reduzida. A porcentagem é 100 menos a distância
            entre as impressões digitais de 64 bits das duas fotos, em proporção: distância 2 dá
            97%, distância 8 dá 88%.
          </p>
          <p>
            Como ler: de 95% para cima costuma ser a mesma foto recomprimida ou reduzida; entre 75%
            e 90%, duas fotos seguidas da mesma cena; abaixo de 60%, fotos diferentes. Por isso só
            as idênticas começam marcadas; clique na miniatura de uma cópia para marcá-la ou use o
            corte da barra.
          </p>
        </InfoHint>
      </div>

      {(changeReference.error ?? keepDuplicates.error) && (
        <Alert variant="destructive">
          <AlertDescription>
            {(changeReference.error ?? keepDuplicates.error)?.message}
          </AlertDescription>
        </Alert>
      )}

      {/* Grupos */}
      <ul className="flex flex-col gap-3">
        {loaded.map((group) => (
          <li key={group.key}>
            <DuplicateGroupCard
              group={group}
              isSelected={isSelected}
              onSelectedChange={select}
              onCompare={(memberPath) => setComparing({ groupKey: group.key, memberPath })}
              onMakeReference={(key, itemId) => changeReference.mutate({ key, item_id: itemId })}
              onKeep={(itemId) => keep([itemId])}
              locked={locked}
            />
          </li>
        ))}
      </ul>
      {groups.isPending && <Skeleton className="h-40 w-full" />}

      {/* Fim da lista: o sentinela pede a próxima página ao aparecer */}
      {groups.data && (
        <div
          ref={loadMore}
          className="flex flex-col gap-2 text-center text-sm text-muted-foreground"
        >
          {groups.isFetchingNextPage && (
            <>
              <Skeleton className="h-32 w-full" />
              <p>Carregando mais grupos…</p>
            </>
          )}
          {groups.isFetchNextPageError && (
            <p>
              Não foi possível carregar mais grupos.{' '}
              <Button variant="link" onClick={() => void groups.fetchNextPage()}>
                Tentar de novo
              </Button>
            </p>
          )}
          {!groups.hasNextPage && <p>{formatCount(total, 'grupo', 'grupos')} no total.</p>}
        </div>
      )}

      {/* Comparação */}
      {openReference && (
        <CompareDialog
          reference={openReference}
          copy={openCopy}
          hasPrevious={openIndex > 0}
          hasNext={openIndex < comparable.length - 1}
          onStep={stepCompare}
          onKeep={() => {
            if (openCopy?.item_id != null) keep([openCopy.item_id])
            setComparing(null)
          }}
          onRemove={() => {
            if (openCopy?.item_id != null) onMove([openCopy.item_id], () => setComparing(null))
          }}
          locked={locked}
          onClose={() => setComparing(null)}
        />
      )}
    </div>
  )
}
