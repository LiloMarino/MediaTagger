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
import { Input } from '@/shared/components/ui/input'
import { Spinner } from '@/shared/components/ui/spinner'

type TagPathDialogProps = {
  title: string
  description: string
  confirmLabel: string
  initialPath: string
  pending: boolean
  error: string | null
  onConfirm: (path: string) => void
  onClose: () => void
}

// O caminho de uma tag a criar ou o novo caminho de uma a renomear. A regra do caminho é do
// servidor, que responde com o motivo.
export function TagPathDialog({
  title,
  description,
  confirmLabel,
  initialPath,
  pending,
  error,
  onConfirm,
  onClose,
}: TagPathDialogProps) {
  const [path, setPath] = useState(initialPath)
  const trimmed = path.trim()

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>{description}</DialogDescription>
        </DialogHeader>
        <form
          className="flex flex-col gap-4"
          onSubmit={(event) => {
            event.preventDefault()
            if (trimmed) onConfirm(trimmed)
          }}
        >
          <Input
            aria-label="Caminho da tag"
            placeholder="Evento/Natal"
            value={path}
            autoFocus
            onChange={(event) => setPath(event.target.value)}
          />
          {error && (
            <Alert variant="destructive">
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              Cancelar
            </Button>
            <Button type="submit" disabled={pending || !trimmed}>
              {pending && <Spinner />}
              {confirmLabel}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
