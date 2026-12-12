import { XIcon } from 'lucide-react'
import { useState } from 'react'

import { useLibraryTags } from '@/shared/api/library'
import { type TagMode } from '@/shared/api/review'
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
  // Quantas fotos a ação alcança, para a pessoa saber onde está mexendo.
  photoCount: number
  pending: boolean
  error: string | null
  onConfirm: (tags: string[]) => void
  onClose: () => void
}

// A escolha das tags de uma ação em lote: cada tag vem da árvore do digiKam.
export function TagsDialog({
  mode,
  photoCount,
  pending,
  error,
  onConfirm,
  onClose,
}: TagsDialogProps) {
  const [chosen, setChosen] = useState<string[]>([])
  const { data: tags, error: tagsError } = useLibraryTags(true)
  const copy = COPY[mode]
  const options = (tags ?? []).map((tag) => tag.path).filter((path) => !chosen.includes(path))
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
          value={null}
          onValueChange={(path) => path !== null && setChosen([...chosen, path])}
          placeholder="Buscar uma tag da árvore do digiKam"
          emptyText="Nenhuma tag encontrada."
        />
        {chosen.length > 0 && (
          <ul className="flex flex-wrap gap-1.5">
            {chosen.map((path) => (
              <li key={path}>
                <Badge variant="secondary">
                  {path}
                  <button
                    type="button"
                    aria-label={`Tirar ${path} da escolha`}
                    onClick={() => setChosen(chosen.filter((item) => item !== path))}
                  >
                    <XIcon />
                  </button>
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
