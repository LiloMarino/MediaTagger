import { useState } from 'react'

import { useLibraryTags } from '@/shared/api/library'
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

type TagsDialogProps = {
  // Quantas mídias a troca alcança, para a pessoa saber onde está mexendo.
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

// A troca das tags das mídias escolhidas: as tags vêm da árvore do digiKam e, sem nenhuma, as
// mídias ficam sem tags.
export function TagsDialog({ photoCount, pending, error, onConfirm, onClose }: TagsDialogProps) {
  const [chosen, setChosen] = useState<string[]>([])
  const library = useLibraryTags(true)
  const options = (library.data ?? [])
    .map((tag) => tag.path)
    .filter((path) => !chosen.includes(path))

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Trocar as tags</DialogTitle>
          <DialogDescription>
            As tags escolhidas substituem as que as mídias têm agora. Sem nenhuma, as mídias ficam
            sem tags. Vale para {formatCount(photoCount, 'mídia', 'mídias')}.
          </DialogDescription>
        </DialogHeader>

        {/* Escolha das tags */}
        <Combobox
          items={options}
          groupBy={branchOf}
          value={null}
          onValueChange={(path) => path !== null && setChosen([...chosen, path])}
          placeholder="Buscar uma tag da árvore do digiKam"
          emptyText="Nenhuma tag encontrada."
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
        {library.error && (
          <Alert variant="destructive">
            <AlertDescription>{library.error.message}</AlertDescription>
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
          <Button disabled={pending} onClick={() => onConfirm(chosen)}>
            Trocar as tags
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
