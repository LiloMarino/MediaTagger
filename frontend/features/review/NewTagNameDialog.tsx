import { useState } from 'react'

import { inTagTree, useLibraryMode } from '@/shared/api/config'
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

const MAX_NAME_LENGTH = 60

type NewTagNameDialogProps = {
  // O ramo que o modelo propôs: fixo, o nome é só a filha dele.
  branch: string
  // O nome que o modelo sugeriu, já no campo.
  suggestedName: string
  pending: boolean
  error: string | null
  onConfirm: (name: string) => void
  onClose: () => void
}

// A mensagem do nome que o servidor recusaria: de 1 a 60 caracteres e sem "/".
function nameProblem(name: string) {
  if (name === '') return 'Escreva o nome da tag.'
  if (name.length > MAX_NAME_LENGTH) return `O nome vai até ${MAX_NAME_LENGTH} caracteres.`
  if (name.includes('/')) return 'O nome não pode ter "/": ele é uma só tag, filha do ramo.'
  return null
}

// O nome da tag nova de um grupo: o ramo fica fixo e a pessoa confirma ou muda o nome.
export function NewTagNameDialog({
  branch,
  suggestedName,
  pending,
  error,
  onConfirm,
  onClose,
}: NewTagNameDialogProps) {
  const [name, setName] = useState(suggestedName)
  const mode = useLibraryMode()
  const trimmed = name.trim()
  const problem = nameProblem(trimmed)

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Aprovar com tag nova</DialogTitle>
          <DialogDescription>
            O modelo achou que este grupo é um assunto que ainda não está {inTagTree(mode)}. A tag
            nasce dentro de {branch}; confirme ou mude o nome.
          </DialogDescription>
        </DialogHeader>

        {/* Nome */}
        <Field data-invalid={(name !== suggestedName && problem !== null) || undefined}>
          <FieldLabel htmlFor="new-tag-name">Nome da tag</FieldLabel>
          <div className="flex items-center gap-1.5">
            <span className="text-sm text-muted-foreground">{branch}/</span>
            <Input
              id="new-tag-name"
              value={name}
              aria-invalid={(name !== suggestedName && problem !== null) || undefined}
              onChange={(event) => setName(event.target.value)}
            />
          </div>
          {name !== suggestedName && problem ? (
            <FieldError>{problem}</FieldError>
          ) : (
            <FieldDescription>Até {MAX_NAME_LENGTH} caracteres, sem "/".</FieldDescription>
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
            Aprovar
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
