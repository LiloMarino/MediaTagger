import { useState } from 'react'

import { useLibraryTags } from '@/shared/api/library'
import { type ReviewTarget, type TagMode, usePresentReviewTags } from '@/shared/api/review'
import { Alert, AlertDescription } from '@/shared/components/ui/alert'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import { Combobox } from '@/shared/components/ui/combobox'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/shared/components/ui/dialog'
import { formatCount } from '@/shared/lib/format'

const COPY: Record<TagMode, { title: string; description: string; confirm: string }> = {
  replace: {
    title: 'Trocar as tags',
    description:
      'As tags escolhidas substituem as que as fotos têm agora. Sem nenhuma, as fotos ficam sem tags.',
    confirm: 'Trocar as tags',
  },
  add: {
    title: 'Acrescentar tags',
    description: 'As tags escolhidas entram junto das que as fotos já têm.',
    confirm: 'Acrescentar',
  },
  remove: {
    title: 'Tirar tags',
    description: 'As tags escolhidas saem das fotos que as têm.',
    confirm: 'Tirar',
  },
}

type TagsDialogProps = {
  mode: TagMode
  // As fotos que a ação alcança; "Tirar" lista as tags que elas levam.
  target: ReviewTarget
  // Quantas fotos a ação alcança, para a pessoa saber onde está mexendo.
  photoCount: number
  pending: boolean
  error: string | null
  onConfirm: (tags: string[]) => void
  onClose: () => void
}

// O ramo de uma tag: o caminho até o pai; a tag sem pai fica na raiz.
function branchOf(path: string) {
  const slash = path.lastIndexOf('/')
  return slash === -1 ? 'Raiz da árvore' : path.slice(0, slash)
}

// A escolha das tags de uma ação em lote: "Trocar" e "Acrescentar" escolhem da árvore do digiKam;
// "Tirar" escolhe entre as tags que as fotos levam.
export function TagsDialog({
  mode,
  target,
  photoCount,
  pending,
  error,
  onConfirm,
  onClose,
}: TagsDialogProps) {
  const [chosen, setChosen] = useState<string[]>([])
  const removing = mode === 'remove'
  const library = useLibraryTags(!removing)
  const present = usePresentReviewTags(target, removing)
  const tagsError = removing ? present.error : library.error
  const counts = new Map((present.data ?? []).map((tag) => [tag.path, tag.count]))
  const paths = removing ? [...counts.keys()] : (library.data ?? []).map((tag) => tag.path)
  const copy = COPY[mode]
  const options = paths.filter((path) => !chosen.includes(path))
  const canConfirm = mode === 'replace' || chosen.length > 0

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{copy.title}</DialogTitle>
          <DialogDescription>
            {copy.description} Vale para {formatCount(photoCount, 'foto', 'fotos')}.
          </DialogDescription>
        </DialogHeader>

        {/* Escolha das tags */}
        <Combobox
          items={options}
          groupBy={branchOf}
          itemDetail={
            removing ? (path) => formatCount(counts.get(path) ?? 0, 'foto', 'fotos') : undefined
          }
          value={null}
          onValueChange={(path) => path !== null && setChosen([...chosen, path])}
          placeholder={
            removing ? 'Buscar entre as tags das fotos' : 'Buscar uma tag da árvore do digiKam'
          }
          emptyText={
            removing && paths.length === 0
              ? 'As fotos escolhidas não têm tags.'
              : 'Nenhuma tag encontrada.'
          }
        />
        {chosen.length > 0 && (
          <ul className="flex flex-wrap gap-1.5">
            {chosen.map((path) => (
              <li key={path}>
                <Badge
                  variant="secondary"
                  removeLabel={`Tirar ${path} da escolha`}
                  onRemove={() => setChosen(chosen.filter((item) => item !== path))}
                >
                  {path}
                </Badge>
              </li>
            ))}
          </ul>
        )}
        {tagsError && (
          <Alert variant="destructive">
            <AlertDescription>{tagsError.message}</AlertDescription>
          </Alert>
        )}
        {error && (
          <Alert variant="destructive">
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        )}

        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Cancelar
          </Button>
          <Button disabled={!canConfirm || pending} onClick={() => onConfirm(chosen)}>
            {copy.confirm}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
