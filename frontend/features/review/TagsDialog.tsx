import { useState } from 'react'

import { useLibraryMode } from '@/shared/api/config'
import { useLibraryTags } from '@/shared/api/library'
import type { TagAction } from '@/shared/api/review'
import { useAppTags } from '@/shared/api/tags'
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
import { Input } from '@/shared/components/ui/input'
import { formatCount } from '@/shared/lib/format'

type TagsDialogProps = {
  // Trocar as tags pelas escolhidas; sem o digiKam, também acrescentar ou tirar.
  action: TagAction
  // Quantas mídias a troca alcança, para a pessoa saber onde está mexendo.
  photoCount: number
  // As tags que as mídias escolhidas têm agora: de onde se tira.
  currentTags: string[]
  pending: boolean
  error: string | null
  onConfirm: (tags: string[]) => void
  onClose: () => void
}

const TITLES: Record<TagAction, string> = {
  replace: 'Trocar as tags',
  add: 'Acrescentar tags',
  remove: 'Tirar tags',
}

const DESCRIPTIONS: Record<TagAction, string> = {
  replace:
    'As tags escolhidas substituem as que as mídias têm agora. Sem nenhuma, as mídias ficam sem tags.',
  add: 'As tags escolhidas se somam às que cada mídia já tem.',
  remove: 'As tags escolhidas saem das mídias; as outras ficam.',
}

// O ramo de uma tag: o caminho até o pai; a tag sem pai fica na raiz.
function branchOf(path: string) {
  const slash = path.lastIndexOf('/')
  return slash === -1 ? 'Raiz da árvore' : path.slice(0, slash)
}

// O caminho escrito com cada parte aparada; vazio quando alguma parte fica vazia.
function cleanPath(text: string) {
  const parts = text.split('/').map((part) => part.trim().replace(/\s+/g, ' '))
  return parts.some((part) => part === '' || part.includes('|')) ? '' : parts.join('/')
}

// As tags das mídias escolhidas: com o digiKam, as que a árvore dele deixa sugerir; sem ele, as da
// lista de tags do app, ou uma nova, que entra na lista. Tirar escolhe entre as que as mídias têm.
export function TagsDialog({
  action,
  photoCount,
  currentTags,
  pending,
  error,
  onConfirm,
  onClose,
}: TagsDialogProps) {
  const [chosen, setChosen] = useState<string[]>([])
  const [newTag, setNewTag] = useState('')
  const withDigikam = useLibraryMode() === 'digikam'
  const digikamTags = useLibraryTags(withDigikam && action !== 'remove')
  const appTags = useAppTags(!withDigikam && action !== 'remove')
  const available =
    action === 'remove'
      ? currentTags
      : withDigikam
        ? (digikamTags.data ?? []).map((tag) => tag.path)
        : (appTags.data?.tags ?? []).map((tag) => tag.path)
  const options = available.filter((path) => !chosen.includes(path))
  const loadError = withDigikam ? digikamTags.error : appTags.error
  const cleanedNewTag = cleanPath(newTag)
  const offersNewTag = !withDigikam && action !== 'remove'

  function addNewTag() {
    if (cleanedNewTag && !chosen.includes(cleanedNewTag)) setChosen([...chosen, cleanedNewTag])
    setNewTag('')
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{TITLES[action]}</DialogTitle>
          <DialogDescription>
            {DESCRIPTIONS[action]} Vale para {formatCount(photoCount, 'mídia', 'mídias')}.
          </DialogDescription>
        </DialogHeader>

        {/* Escolha das tags */}
        <Combobox
          items={options}
          groupBy={branchOf}
          value={null}
          onValueChange={(path) => path !== null && setChosen([...chosen, path])}
          placeholder={
            action === 'remove'
              ? 'Buscar uma tag das mídias escolhidas'
              : withDigikam
                ? 'Buscar uma tag da árvore do digiKam'
                : 'Buscar uma tag da lista de tags'
          }
          emptyText="Nenhuma tag encontrada."
        />

        {/* Tag nova, que entra na lista de tags */}
        {offersNewTag && (
          <div className="flex items-center gap-2">
            <Input
              aria-label="Tag nova"
              placeholder="Tag nova, como Evento/Formatura"
              value={newTag}
              onChange={(event) => setNewTag(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === 'Enter') {
                  event.preventDefault()
                  addNewTag()
                }
              }}
            />
            <Button variant="outline" disabled={!cleanedNewTag} onClick={addNewTag}>
              Criar
            </Button>
          </div>
        )}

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
                  {offersNewTag && !available.includes(path) && ' (nova)'}
                </Badge>
              </li>
            ))}
          </ul>
        )}
        {loadError && (
          <Alert variant="destructive">
            <AlertDescription>{loadError.message}</AlertDescription>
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
          <Button
            disabled={pending || (action !== 'replace' && chosen.length === 0)}
            onClick={() => onConfirm(chosen)}
          >
            {TITLES[action]}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
