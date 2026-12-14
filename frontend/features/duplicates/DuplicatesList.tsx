import { useState } from 'react'
import { toast } from 'sonner'

import { InfoHint } from '@/shared/components/InfoHint'
import { Alert, AlertDescription } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import { SelectionBar } from '@/shared/components/ui/selection-bar'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Spinner } from '@/shared/components/ui/spinner'
import { formatCount, formatNumber } from '@/shared/lib/format'
import { UNDO_TOAST_MS } from '@/shared/lib/undoToast'

import {
  type DuplicateMoveItem,
  type DuplicateMovePreview,
  useChangeReference,
  useDuplicateGroups,
  useKeepDuplicates,
  useRestoreDuplicates,
} from './api'
import { DuplicateGroupCard } from './DuplicateGroupCard'

type DuplicatesListProps = {
  preview: DuplicateMovePreview
  onMove: (itemIds: number[], onDone: () => void) => void
  moving: boolean
}

// A escolha parte de um padrão (as idênticas marcadas, as parecidas não, ou nada marcado) e cada
// cópia que a pessoa liga ou desliga entra como exceção.
type Base = 'identical' | 'none'

// Os grupos em lista, com a seleção por cópia. A seleção vale para a prévia inteira, inclusive os
// grupos de páginas ainda não carregadas.
export function DuplicatesList({ preview, onMove, moving }: DuplicatesListProps) {
  const groups = useDuplicateGroups(true)
  const changeReference = useChangeReference()
  const keepDuplicates = useKeepDuplicates()
  const restoreDuplicates = useRestoreDuplicates()
  const [base, setBase] = useState<Base>('identical')
  const [overrides, setOverrides] = useState<Record<number, boolean>>({})

  const loaded = groups.data?.pages.flatMap((page) => page.groups) ?? []
  const total = groups.data?.pages[0]?.total ?? 0

  const isSelected = (itemId: number, kind: DuplicateMoveItem['kind']) =>
    overrides[itemId] ?? (base === 'identical' && kind === 'exact')
  const kindOf = new Map(preview.items.map((item) => [item.item_id, item.kind]))
  const selectedIds = preview.items
    .filter((item) => isSelected(item.item_id, item.kind))
    .map((item) => item.item_id)
  const identical = preview.items.filter((item) => item.kind === 'exact')

  const select = (itemId: number, selected: boolean) =>
    setOverrides((current) => ({ ...current, [itemId]: selected }))

  const markIdentical = () =>
    setOverrides((current) => ({
      ...current,
      ...Object.fromEntries(identical.map((item) => [item.item_id, true])),
    }))

  const clear = () => {
    setBase('none')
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
                      'Busca de duplicatas na fila: a cópia volta ao grupo quando ela terminar.',
                    ),
                  (error: Error) => toast.error(error.message),
                ),
            },
          }),
      },
    )

  const reset = () => {
    setBase('identical')
    setOverrides({})
  }

  return (
    <div className="flex flex-col gap-4">
      {/* Barra de ação */}
      <SelectionBar sticky className="flex flex-wrap items-center gap-2">
        <span>
          {formatNumber(selectedIds.length)} de{' '}
          {formatCount(preview.items.length, 'cópia', 'cópias')} marcadas
        </span>
        <div className="flex flex-wrap gap-1.5">
          <Button variant="outline" size="sm" onClick={markIdentical}>
            Marcar todas as idênticas ({formatNumber(identical.length)})
          </Button>
          <Button variant="outline" size="sm" onClick={clear}>
            Desmarcar tudo
          </Button>
          <Button
            variant="outline"
            size="sm"
            disabled={selectedIds.length === 0 || keepDuplicates.isPending}
            onClick={() => keep(selectedIds)}
          >
            Manter as duas ({formatNumber(selectedIds.length)})
          </Button>
          <Button
            size="sm"
            disabled={selectedIds.length === 0 || moving}
            onClick={() => onMove(selectedIds, reset)}
          >
            {moving && <Spinner />}
            Tirar {formatCount(selectedIds.length, 'cópia', 'cópias')}
          </Button>
        </div>
      </SelectionBar>

      {/* Como ler a lista */}
      <div className="flex items-start gap-1.5 text-sm text-muted-foreground">
        <p>
          As cópias marcadas vão para a Lixeira, com o caminho que têm na entrada; a referência de
          cada grupo fica. A cópia desmarcada continua no grupo, por decidir, e fica fora da
          classificação e da limpeza até ser tirada ou mantida. Manter as duas diz que a cópia não é
          duplicata: ela sai do grupo e segue o fluxo comum, da classificação em diante.
        </p>
        <InfoHint>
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
            e 90%, duas fotos seguidas da mesma cena; abaixo de 60%, fotos diferentes. Por isso as
            parecidas começam desmarcadas.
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
              isSelected={(itemId) => isSelected(itemId, kindOf.get(itemId) ?? 'perceptual')}
              onSelectedChange={select}
              onMakeReference={(key, itemId) => changeReference.mutate({ key, item_id: itemId })}
              onKeep={(itemId) => keep([itemId])}
            />
          </li>
        ))}
      </ul>
      {groups.isPending && <Skeleton className="h-40 w-full" />}

      {/* Paginação */}
      {groups.data && (
        <div className="flex flex-wrap items-center gap-3 text-sm text-muted-foreground">
          <span>
            Mostrando {formatNumber(loaded.length)} de {formatCount(total, 'grupo', 'grupos')}.
          </span>
          {groups.hasNextPage && (
            <Button
              variant="outline"
              size="sm"
              disabled={groups.isFetchingNextPage}
              onClick={() => groups.fetchNextPage()}
            >
              Mostrar mais
            </Button>
          )}
        </div>
      )}
    </div>
  )
}
