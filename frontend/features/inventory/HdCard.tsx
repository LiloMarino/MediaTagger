import { useState } from 'react'

import type { ConfigResponse } from '@/shared/api/config'
import { type ConfigField, useConfigField } from '@/shared/api/configField'
import { useStartHdInventory } from '@/shared/api/hd'
import type { JobInfo } from '@/shared/api/jobs'
import { ConfigFieldHeader } from '@/shared/components/ConfigFieldHeader'
import { PathBrowserDialog } from '@/shared/components/PathBrowserDialog'
import { PathField } from '@/shared/components/PathField'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'
import { Field, FieldDescription, FieldError, FieldGroup } from '@/shared/components/ui/field'
import { Spinner } from '@/shared/components/ui/spinner'
import { QUEUE_NOTE, QUEUED_NOTICE } from '@/shared/lib/jobCopy'

type ExcludedFoldersFieldProps = {
  field: ConfigField<string[]>
  // Onde o navegador de pastas abre: a pasta do HD.
  startPath: string
}

// As pastas que o inventário do HD não percorre: cada uma entra pelo navegador e sai pelo botão
// ao lado; a lista grava a cada mudança.
function ExcludedFoldersField({ field, startPath }: ExcludedFoldersFieldProps) {
  const [browsing, setBrowsing] = useState(false)
  const folders = field.draft
  const error = field.error ?? undefined

  return (
    <Field data-invalid={error ? true : undefined}>
      <ConfigFieldHeader label="Pastas excluídas" status={field.status} />
      {folders.length > 0 && (
        <ul className="flex flex-col gap-1.5">
          {folders.map((path) => (
            <li
              key={path}
              className="flex items-center justify-between gap-2 rounded-lg border px-3 py-1.5 text-sm"
            >
              <span className="break-all">{path}</span>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                aria-label={`Tirar ${path} das pastas excluídas`}
                onClick={() => field.change(folders.filter((folder) => folder !== path))}
              >
                Tirar
              </Button>
            </li>
          ))}
        </ul>
      )}
      <div>
        <Button type="button" variant="outline" onClick={() => setBrowsing(true)}>
          Excluir uma pasta…
        </Button>
      </div>
      <FieldDescription>
        O inventário não entra nestas pastas. As pastas ocultas e as de sistema (a lixeira e os
        pontos de restauração) já ficam de fora.
      </FieldDescription>
      <FieldError>{error}</FieldError>
      <PathBrowserDialog
        open={browsing}
        onOpenChange={setBrowsing}
        kind="folder"
        startPath={startPath}
        onSelect={(path) => {
          if (!folders.includes(path)) field.change([...folders, path])
        }}
      />
    </Field>
  )
}

type HdCardProps = {
  hd: ConfigResponse['config']['hd']
  // A tarefa em andamento, se houver: com ela, o inventário do HD entra na fila.
  job: JobInfo | null | undefined
}

// O HD como origem própria: a pasta, as pastas excluídas e o início do inventário, que só lê.
export function HdCard({ hd, job }: HdCardProps) {
  const source = useConfigField('hd.source', hd.source)
  const excluded = useConfigField('hd.excluded', hd.excluded)
  const start = useStartHdInventory()

  const blockedReason = !source.draft.trim() ? 'Escolha a pasta do HD, acima.' : null

  // A pasta digitada que ainda espera a pausa grava antes de o inventário ler a configuração.
  async function run() {
    if (await source.flush()) start.mutate()
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Inventário do HD</CardTitle>
        <CardDescription>
          Só lê o HD, sem mexer em nenhum arquivo: conta o que há de cada tipo e quanto ocupa, e diz
          quais fotos e vídeos já estão na Biblioteca. O HD não passa pela Limpeza, pela
          Classificação nem pela Revisão. Para levar uma parte dele pelo fluxo, aponte a pasta de
          entrada para uma pasta do HD.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {/* Pastas */}
        <FieldGroup>
          <PathField
            label="Pasta do HD"
            description="A pasta que o inventário do HD percorre, separada da pasta de entrada."
            kind="folder"
            field={source}
          />
          <ExcludedFoldersField field={excluded} startPath={source.draft} />
        </FieldGroup>

        {/* Início */}
        <div className="flex flex-col items-start gap-2">
          <Button disabled={blockedReason !== null || start.isPending} onClick={() => void run()}>
            {start.isPending && <Spinner />}
            Inventariar o HD
          </Button>
          {blockedReason && <p className="text-sm text-muted-foreground">{blockedReason}</p>}
          {!blockedReason && job && <p className="text-sm text-muted-foreground">{QUEUE_NOTE}</p>}
          {start.data?.status === 'queued' && (
            <p className="text-sm text-muted-foreground">{QUEUED_NOTICE}</p>
          )}
        </div>
        {start.error && (
          <Alert variant="destructive">
            <AlertTitle>Não foi possível iniciar o inventário do HD</AlertTitle>
            <AlertDescription>{start.error.message}</AlertDescription>
          </Alert>
        )}
      </CardContent>
    </Card>
  )
}
