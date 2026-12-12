import { ArrowUpIcon, FileIcon, FolderIcon, HardDriveIcon } from 'lucide-react'
import { useState } from 'react'

import { type BrowseKind, useBrowse } from '@/shared/api/browse'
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
import { Spinner } from '@/shared/components/ui/spinner'

type PathBrowserDialogProps = {
  open: boolean
  onOpenChange: (open: boolean) => void
  kind: BrowseKind
  extension?: string
  startPath: string
  onSelect: (path: string) => void
}

export function PathBrowserDialog({
  open,
  onOpenChange,
  kind,
  extension,
  startPath,
  onSelect,
}: PathBrowserDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent size="lg">
        <DialogHeader>
          <DialogTitle>{kind === 'folder' ? 'Escolher pasta' : 'Escolher arquivo'}</DialogTitle>
          <DialogDescription>
            {kind === 'folder'
              ? 'Entre nas pastas e escolha a que você quer.'
              : `Entre nas pastas e escolha o arquivo${extension ? ` ${extension}` : ''}.`}
          </DialogDescription>
        </DialogHeader>
        <BrowserBody
          kind={kind}
          extension={extension}
          startPath={startPath}
          onSelect={(path) => {
            onSelect(path)
            onOpenChange(false)
          }}
        />
      </DialogContent>
    </Dialog>
  )
}

type BrowserBodyProps = Pick<
  PathBrowserDialogProps,
  'kind' | 'extension' | 'startPath' | 'onSelect'
>

function BrowserBody({ kind, extension, startPath, onSelect }: BrowserBodyProps) {
  const [path, setPath] = useState(startPath)
  const { data, error, isFetching } = useBrowse(path, kind, extension)

  return (
    <div className="flex flex-col gap-3">
      {/* Caminho atual e navegação */}
      <div className="flex items-center gap-2">
        <Button
          variant="outline"
          size="icon"
          aria-label="Subir uma pasta"
          disabled={data?.parent == null}
          onClick={() => setPath(data?.parent ?? '')}
        >
          <ArrowUpIcon />
        </Button>
        <Button variant="outline" size="icon" aria-label="Discos" onClick={() => setPath('')}>
          <HardDriveIcon />
        </Button>
        <p className="min-w-0 flex-1 truncate text-sm text-muted-foreground">
          {data ? data.path || 'Discos' : path || 'Discos'}
        </p>
        {isFetching && <Spinner />}
      </div>

      {error && (
        <Alert variant="destructive">
          <AlertDescription>{error.message}</AlertDescription>
        </Alert>
      )}

      {/* Conteúdo da pasta */}
      <ul className="max-h-80 overflow-y-auto rounded-lg border p-1">
        {data?.entries.map((entry) => (
          <li key={entry.path}>
            <Button
              variant="ghost"
              className="w-full justify-start"
              onClick={() => (entry.is_dir ? setPath(entry.path) : onSelect(entry.path))}
            >
              {entry.is_dir ? <FolderIcon /> : <FileIcon />}
              {entry.name}
            </Button>
          </li>
        ))}
        {data?.entries.length === 0 && (
          <li className="px-2.5 py-2 text-sm text-muted-foreground">Nada para mostrar aqui.</li>
        )}
      </ul>

      {kind === 'folder' && (
        <DialogFooter>
          <Button disabled={!data?.path} onClick={() => data && onSelect(data.path)}>
            Escolher esta pasta
          </Button>
        </DialogFooter>
      )}
    </div>
  )
}
