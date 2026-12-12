import { useState } from 'react'

import { InfoHint } from '@/shared/components/InfoHint'
import { Button } from '@/shared/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'
import { Spinner } from '@/shared/components/ui/spinner'
import { formatCount, formatNumber } from '@/shared/lib/format'

import type { DuplicateMovePreview } from './api'
import { DuplicateRow } from './DuplicateRow'

const PAGE_SIZE = 50

type DuplicatesListProps = {
  preview: DuplicateMovePreview
  onMove: (itemIds: number[]) => void
  moving: boolean
}

// A prévia em lista: só as exatas começam marcadas, e a perceptual entra quando a pessoa marca. A
// seleção é estado da tela, iniciado a partir da prévia; uma prévia nova remonta a lista.
export function DuplicatesList({ preview, onMove, moving }: DuplicatesListProps) {
  const [selected, setSelected] = useState(
    () =>
      new Set(preview.items.filter((item) => item.kind === 'exact').map((item) => item.item_id)),
  )
  const [page, setPage] = useState(0)

  const exact = preview.items.filter((item) => item.kind === 'exact')
  const perceptual = preview.items.filter((item) => item.kind === 'perceptual')
  const pages = Math.max(1, Math.ceil(preview.items.length / PAGE_SIZE))
  const visible = preview.items.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE)

  function setKind(items: typeof preview.items, marked: boolean) {
    setSelected((current) => {
      const next = new Set(current)
      for (const item of items) {
        if (marked) next.add(item.item_id)
        else next.delete(item.item_id)
      }
      return next
    })
  }

  function toggle(itemId: number, marked: boolean) {
    setSelected((current) => {
      const next = new Set(current)
      if (marked) next.add(itemId)
      else next.delete(itemId)
      return next
    })
  }

  return (
    <div className="flex flex-col gap-4">
      {/* Resumo e ações */}
      <Card>
        <CardHeader>
          <div className="flex items-center gap-1.5">
            <CardTitle>
              {formatNumber(selected.size)} de{' '}
              {formatCount(preview.items.length, 'marcada', 'marcadas')} para mover
            </CardTitle>
            <InfoHint>
              <p>
                Exata: o mesmo conteúdo (os pixels da foto ou os pacotes do vídeo), mesmo que o
                arquivo tenha outro nome ou outros metadados.
              </p>
              <p>
                Perceptual: a mesma foto recomprimida ou reduzida, conferida pedaço a pedaço nas
                miniaturas. A distância é quantos dos 64 bits da impressão digital das duas fotos
                diferem: 0 é idêntica, e quanto maior, mais as duas se afastam. O limite da
                Configuração é a maior distância que vira candidata.
              </p>
            </InfoHint>
          </div>
          <CardDescription>
            Vão para {preview.destination_folder}, com o mesmo caminho que têm na entrada. Quem
            ficar desmarcado deixa de ser duplicata e segue o fluxo comum, da classificação em
            diante.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" size="sm" onClick={() => setKind(exact, true)}>
              Marcar as exatas ({formatNumber(exact.length)})
            </Button>
            <Button variant="outline" size="sm" onClick={() => setKind(exact, false)}>
              Desmarcar as exatas
            </Button>
            <Button variant="outline" size="sm" onClick={() => setKind(perceptual, true)}>
              Marcar as perceptuais ({formatNumber(perceptual.length)})
            </Button>
            <Button variant="outline" size="sm" onClick={() => setKind(perceptual, false)}>
              Desmarcar as perceptuais
            </Button>
          </div>
          <div>
            <Button disabled={selected.size === 0 || moving} onClick={() => onMove([...selected])}>
              {moving && <Spinner />}
              Mover {formatCount(selected.size, 'duplicata', 'duplicatas')}
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* Listagem */}
      <ul className="flex flex-col gap-2">
        {visible.map((item) => (
          <DuplicateRow
            key={item.item_id}
            item={item}
            selected={selected.has(item.item_id)}
            onSelectedChange={(marked) => toggle(item.item_id, marked)}
          />
        ))}
      </ul>

      {/* Paginação */}
      {pages > 1 && (
        <div className="flex items-center justify-center gap-3">
          <Button
            variant="outline"
            size="sm"
            disabled={page === 0}
            onClick={() => setPage(page - 1)}
          >
            Anterior
          </Button>
          <p className="text-sm text-muted-foreground">
            Página {formatNumber(page + 1)} de {formatNumber(pages)}
          </p>
          <Button
            variant="outline"
            size="sm"
            disabled={page >= pages - 1}
            onClick={() => setPage(page + 1)}
          >
            Próxima
          </Button>
        </div>
      )}
    </div>
  )
}
