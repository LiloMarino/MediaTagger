import { useState } from 'react'

import { Alert, AlertDescription } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/shared/components/ui/dialog'
import { Field, FieldDescription, FieldError, FieldLabel } from '@/shared/components/ui/field'
import { Input } from '@/shared/components/ui/input'

const MAX_SEGMENT_LENGTH = 60
const MIN_SEGMENTS = 2

type SuggestedTagRenameDialogProps = {
  // O caminho que o modelo sugeriu, já no campo.
  suggestedPath: string
  pending: boolean
  error: string | null
  onConfirm: (path: string) => void
  onClose: () => void
}

// A mensagem do caminho que o servidor recusaria: "Ramo/Nome" com ao menos dois níveis, de 1 a 60
// caracteres cada.
function pathProblem(path: string) {
  const segments = path.split('/').map((segment) => segment.trim())
  if (segments.length < MIN_SEGMENTS || segments.some((segment) => segment === '')) {
    return 'Escreva o caminho com ao menos dois níveis, como Ramo/Nome.'
  }
  if (segments.some((segment) => segment.length > MAX_SEGMENT_LENGTH)) {
    return `Cada nível vai até ${MAX_SEGMENT_LENGTH} caracteres.`
  }
  return null
}

// O caminho da tag sugerida, editável antes de ela ser aplicada às mídias dos grupos.
export function SuggestedTagRenameDialog({
  suggestedPath,
  pending,
  error,
  onConfirm,
  onClose,
}: SuggestedTagRenameDialogProps) {
  const [path, setPath] = useState(suggestedPath)
  const trimmed = path.trim()
  const problem = pathProblem(trimmed)

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Renomear a tag sugerida</DialogTitle>
          <DialogDescription>
            A tag com o caminho que você escrever é acrescentada às mídias de todos os grupos que a
            pediram, junto das tags que cada um já tem.
          </DialogDescription>
        </DialogHeader>

        {/* Caminho */}
        <Field data-invalid={(path !== suggestedPath && problem !== null) || undefined}>
          <FieldLabel htmlFor="suggested-tag-path">Caminho da tag</FieldLabel>
          <Input
            id="suggested-tag-path"
            value={path}
            aria-invalid={(path !== suggestedPath && problem !== null) || undefined}
            onChange={(event) => setPath(event.target.value)}
          />
          {path !== suggestedPath && problem ? (
            <FieldError>{problem}</FieldError>
          ) : (
            <FieldDescription>
              Níveis separados por "/", de 1 a {MAX_SEGMENT_LENGTH} caracteres cada.
            </FieldDescription>
          )}
        </Field>

        {error && (
          <Alert variant="destructive">
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        )}

        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Cancelar
          </Button>
          <Button disabled={problem !== null || pending} onClick={() => onConfirm(trimmed)}>
            Criar e aplicar
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
