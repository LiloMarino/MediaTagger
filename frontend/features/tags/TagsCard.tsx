import { PencilIcon, PlusIcon, Trash2Icon } from 'lucide-react'
import { type ReactNode, useState } from 'react'

import { type AppTag, useAppTags } from '@/shared/api/tags'
import { EmptyCard } from '@/shared/components/EmptyCard'
import { Alert, AlertDescription } from '@/shared/components/ui/alert'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/shared/components/ui/tooltip'
import { formatCount } from '@/shared/lib/format'

import { useCreateTag, useDeleteTag, useRenameTag } from './api'
import { DeleteTagDialog } from './DeleteTagDialog'
import { TagPathDialog } from './TagPathDialog'

// O que está aberto: criar (com o ramo já escrito), renomear ou apagar uma tag.
type Editing =
  | { kind: 'create'; prefix: string }
  | { kind: 'rename'; tag: AppTag }
  | { kind: 'delete'; tag: AppTag }

function depthOf(path: string) {
  return path.split('/').length - 1
}

function nameOf(path: string) {
  return path.slice(path.lastIndexOf('/') + 1)
}

type RowActionProps = { label: string; onClick: () => void; children: ReactNode }

function RowAction({ label, onClick, children }: RowActionProps) {
  return (
    <Tooltip>
      <TooltipTrigger
        render={<Button variant="ghost" size="icon" aria-label={label} onClick={onClick} />}
      >
        {children}
      </TooltipTrigger>
      <TooltipContent>{label}</TooltipContent>
    </Tooltip>
  )
}

// A lista de tags em árvore, com criar, renomear e apagar. Mexer na lista muda o que o modelo pode
// sugerir daí em diante; os sidecars que já estão na Biblioteca ficam como estão.
export function TagsCard() {
  const tags = useAppTags(true)
  const create = useCreateTag()
  const rename = useRenameTag()
  const remove = useDeleteTag()
  const [editing, setEditing] = useState<Editing | null>(null)

  const close = () => {
    setEditing(null)
    create.reset()
    rename.reset()
    remove.reset()
  }
  const list = tags.data?.tags ?? []

  return (
    <Card>
      <CardHeader className="flex flex-row items-start justify-between gap-4">
        <div className="flex flex-col gap-1.5">
          <CardTitle>Lista de tags</CardTitle>
          <CardDescription>
            A lista nasce com as tags dos sidecars da Biblioteca e recebe as tags novas aprovadas na
            Revisão. O modelo sugere as tags sem filhas e as que já foram dadas a alguma foto.
          </CardDescription>
        </div>
        <Button onClick={() => setEditing({ kind: 'create', prefix: '' })}>
          <PlusIcon />
          Nova tag
        </Button>
      </CardHeader>
      <CardContent className="flex flex-col gap-3 text-sm">
        {tags.error && (
          <Alert variant="destructive">
            <AlertDescription>{tags.error.message}</AlertDescription>
          </Alert>
        )}
        {tags.isPending && <Skeleton className="h-40 w-full" />}
        {tags.data && list.length === 0 && (
          <EmptyCard title="Nenhuma tag ainda">
            A Biblioteca não tem fotos com tags nos sidecars. Crie as primeiras tags, como
            Evento/Natal ou Lugar/Praia, ou deixe a Revisão criá-las.
          </EmptyCard>
        )}
        {list.length > 0 && (
          <ul className="flex flex-col rounded-lg ring-1 ring-foreground/10">
            {list.map((tag) => (
              <li
                key={tag.path}
                className="flex items-center gap-2 border-b px-3 py-1.5 last:border-b-0"
                style={{ paddingLeft: `${0.75 + depthOf(tag.path) * 1.25}rem` }}
              >
                <span className={tag.has_children ? 'font-medium' : undefined}>
                  {nameOf(tag.path)}
                </span>
                {tag.usage > 0 && (
                  <span className="text-xs text-muted-foreground">
                    {formatCount(tag.usage, 'foto', 'fotos')}
                  </span>
                )}
                {!tag.suggestible && <Badge variant="secondary">só organiza</Badge>}
                <span className="ml-auto flex items-center">
                  <RowAction
                    label={`Nova tag dentro de ${tag.path}`}
                    onClick={() => setEditing({ kind: 'create', prefix: `${tag.path}/` })}
                  >
                    <PlusIcon />
                  </RowAction>
                  <RowAction
                    label={`Renomear ${tag.path}`}
                    onClick={() => setEditing({ kind: 'rename', tag })}
                  >
                    <PencilIcon />
                  </RowAction>
                  <RowAction
                    label={`Apagar ${tag.path}`}
                    onClick={() => setEditing({ kind: 'delete', tag })}
                  >
                    <Trash2Icon />
                  </RowAction>
                </span>
              </li>
            ))}
          </ul>
        )}
      </CardContent>

      {/* Criar, renomear e apagar */}
      {editing?.kind === 'create' && (
        <TagPathDialog
          title="Nova tag"
          description="O caminho da tag, com uma / entre os níveis: Evento/Formatura. Os níveis que faltam são criados junto."
          confirmLabel="Criar"
          initialPath={editing.prefix}
          pending={create.isPending}
          error={create.error?.message ?? null}
          onConfirm={(path) => create.mutate(path, { onSuccess: close })}
          onClose={close}
        />
      )}
      {editing?.kind === 'rename' && (
        <TagPathDialog
          title={`Renomear ${editing.tag.path}`}
          description="O caminho novo vale também para as tags abaixo dela, e pode mudar de ramo. As fotos que já estão na Biblioteca continuam com o nome antigo no sidecar."
          confirmLabel="Renomear"
          initialPath={editing.tag.path}
          pending={rename.isPending}
          error={rename.error?.message ?? null}
          onConfirm={(newPath) =>
            rename.mutate({ path: editing.tag.path, newPath }, { onSuccess: close })
          }
          onClose={close}
        />
      )}
      {editing?.kind === 'delete' && (
        <DeleteTagDialog
          tag={editing.tag}
          below={list.filter((tag) => tag.path.startsWith(`${editing.tag.path}/`)).length}
          pending={remove.isPending}
          error={remove.error?.message ?? null}
          onConfirm={() => remove.mutate(editing.tag.path, { onSuccess: close })}
          onClose={close}
        />
      )}
    </Card>
  )
}
