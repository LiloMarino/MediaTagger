import { ChevronLeftIcon, ChevronRightIcon, Trash2Icon } from 'lucide-react'
import type { KeyboardEvent } from 'react'

import { PreviewImage } from '@/shared/components/PreviewImage'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/shared/components/ui/dialog'
import { Kbd } from '@/shared/components/ui/kbd'
import { Table, TableBody, TableCell, TableRow } from '@/shared/components/ui/table'
import { formatDateTimeShort, formatNumber, formatSize } from '@/shared/lib/format'

import type { GroupMember } from './api'

type CompareDialogProps = {
  reference: GroupMember
  // A cópia aberta; a janela fecha quando ela some do grupo.
  copy: GroupMember | null
  hasPrevious: boolean
  hasNext: boolean
  onStep: (step: number) => void
  onKeep: () => void
  onRemove: () => void
  removing: boolean
  onClose: () => void
}

const PREVIEW_URL = (member: GroupMember) => `/api/duplicates/members/${member.member_id}/preview`

// Na entrada, a pasta a partir dela; na Biblioteca, a pasta inteira.
function folderOf(member: GroupMember) {
  const parts = (member.location === 'inbox' ? member.relative_path : member.path).split(/[\\/]/)
  const folder = parts.slice(0, -1).join('/')
  return member.location === 'inbox' ? ['Entrada', folder].filter(Boolean).join('/') : folder
}

function sizeOf(member: GroupMember) {
  const resolution =
    member.width && member.height
      ? `${formatNumber(member.width)} × ${formatNumber(member.height)}`
      : null
  return [resolution, formatSize(member.size)].filter(Boolean).join(' · ')
}

function dateOf(member: GroupMember) {
  return member.taken_at ? formatDateTimeShort(member.taken_at) : '—'
}

// A referência à esquerda e a cópia à direita na prévia de 1600 px, com os metadados lado a lado:
// o valor da cópia que difere do da referência fica destacado.
export function CompareDialog({
  reference,
  copy,
  hasPrevious,
  hasNext,
  onStep,
  onKeep,
  onRemove,
  removing,
  onClose,
}: CompareDialogProps) {
  const handleKeyDown = (event: KeyboardEvent) => {
    if (event.ctrlKey || event.metaKey || event.altKey) return
    if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return
    event.preventDefault()
    const step = event.key === 'ArrowLeft' ? -1 : 1
    if (step < 0 ? hasPrevious : hasNext) onStep(step)
  }

  const rows = copy && [
    { label: 'Resolução e tamanho', reference: sizeOf(reference), copy: sizeOf(copy) },
    { label: 'Data', reference: dateOf(reference), copy: dateOf(copy) },
    { label: 'Pasta', reference: folderOf(reference), copy: folderOf(copy) },
  ]

  return (
    <Dialog open={copy !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent size="wide" onKeyDown={handleKeyDown}>
        {copy && rows && (
          <>
            <DialogHeader>
              <DialogTitle className="pr-8">
                Comparar: parecida a {formatNumber(copy.similarity ?? 0)}%
              </DialogTitle>
              <DialogDescription>
                A referência à esquerda, a cópia à direita, na prévia de 1600 px.
              </DialogDescription>
            </DialogHeader>

            {/* Prévias */}
            <div className="grid gap-4 sm:grid-cols-2">
              {[reference, copy].map((member) => (
                <div key={member.member_id} className="flex min-w-0 flex-col gap-2">
                  <PreviewImage
                    src={PREVIEW_URL(member)}
                    alt={member.relative_path}
                    size="compact"
                  />
                  <div className="flex min-w-0 items-center gap-1.5 text-xs text-muted-foreground">
                    {member === reference ? (
                      <Badge variant="success">Fica</Badge>
                    ) : (
                      <Badge variant="warning">
                        Parecida · {formatNumber(member.similarity ?? 0)}%
                      </Badge>
                    )}
                    {member.location === 'library' && <Badge variant="outline">Biblioteca</Badge>}
                    <span className="truncate" title={member.path}>
                      {member.relative_path.split(/[\\/]/).slice(-1)[0]}
                    </span>
                  </div>
                </div>
              ))}
            </div>

            {/* Metadados */}
            <Table className="table-fixed">
              <TableBody>
                {rows.map((row) => (
                  <TableRow key={row.label}>
                    <TableCell className="w-44 text-muted-foreground">{row.label}</TableCell>
                    <TableCell className="whitespace-normal break-all">{row.reference}</TableCell>
                    <TableCell
                      className="whitespace-normal break-all"
                      tone={row.copy === row.reference ? 'default' : 'changed'}
                    >
                      {row.copy}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>

            {/* Ações */}
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="outline" disabled={!hasPrevious} onClick={() => onStep(-1)}>
                <ChevronLeftIcon data-icon="inline-start" />
                <Kbd>←</Kbd>
                <span className="sr-only">Cópia anterior</span>
              </Button>
              <Button variant="outline" disabled={!hasNext} onClick={() => onStep(1)}>
                <Kbd>→</Kbd>
                <ChevronRightIcon data-icon="inline-end" />
                <span className="sr-only">Próxima cópia</span>
              </Button>
              <span className="ml-auto flex flex-wrap items-center gap-2">
                <Button variant="outline" onClick={onKeep}>
                  Manter as duas
                </Button>
                <Button disabled={removing} onClick={onRemove}>
                  <Trash2Icon data-icon="inline-start" />
                  Tirar a cópia
                </Button>
              </span>
            </div>
          </>
        )}
      </DialogContent>
    </Dialog>
  )
}
