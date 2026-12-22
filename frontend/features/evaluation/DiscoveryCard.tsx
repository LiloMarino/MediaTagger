import { useState } from 'react'

import type { ConfigField } from '@/shared/api/configField'
import type { JobInfo } from '@/shared/api/jobs'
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
import { Field, FieldDescription, FieldGroup, FieldLabel } from '@/shared/components/ui/field'
import { Input } from '@/shared/components/ui/input'
import { Separator } from '@/shared/components/ui/separator'
import { Spinner } from '@/shared/components/ui/spinner'
import { formatCount } from '@/shared/lib/format'
import { QUEUE_NOTE } from '@/shared/lib/jobCopy'

import { useDiscoveryOverview, useExportDiscovery, useStartDiscovery } from './api'
import { DiscoveryResults } from './DiscoveryResults'

// Um caminho que só vale nesta tela: o PathField sem gravar na configuração.
function useLocalPath(): ConfigField<string> {
  const [draft, setDraft] = useState('')
  return {
    draft,
    value: draft.trim(),
    status: 'idle',
    error: null,
    change: (next) => setDraft(next),
    flush: () => Promise.resolve(true),
  }
}

// "nomic-embed-text-v1.5, bge-m3" vira a lista de nomes, sem vazios.
function parseModels(text: string) {
  return text
    .split(',')
    .map((name) => name.trim())
    .filter((name) => name !== '')
}

type DiscoveryCardProps = {
  // A tarefa em andamento, se houver: com ela, a medição entra na fila.
  job: JobInfo | null | undefined
}

export function DiscoveryCard({ job }: DiscoveryCardProps) {
  const { data: overview, error: overviewError } = useDiscoveryOverview()
  const folder = useLocalPath()
  const csv = useLocalPath()
  // Nulo enquanto a pessoa não mexe: vale a sugestão do servidor.
  const [typedModels, setTypedModels] = useState<string | null>(null)
  const exportGroups = useExportDiscovery()
  const start = useStartDiscovery()

  const models = typedModels ?? overview?.default_models.join(', ') ?? ''
  const noGroups = overview?.exportable === 0

  const runExport = () =>
    exportGroups.mutate(folder.value as string, {
      // O CSV que acabou de sair é o que a pessoa vai preencher e medir.
      onSuccess: (result) => csv.change(result.path),
    })

  return (
    <Card>
      <CardHeader>
        <CardTitle>Descoberta de categorias</CardTitle>
        <CardDescription>
          Mede se os nomes que o modelo deu aos grupos que ficaram sem tag se juntam por parecença
          do jeito que você os juntaria, para que "Praia" e "Litoral" virem uma sugestão só. Exporte
          os grupos, escreva à mão o grupo de cada linha e meça cada modelo de embedding.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {overviewError && <p className="text-sm text-destructive">{overviewError.message}</p>}

        {/* Exportar */}
        <section className="flex flex-col gap-3">
          <h3 className="text-sm font-medium">1. Exportar os grupos</h3>
          {noGroups ? (
            <Alert>
              <AlertTitle>Ainda não há grupos sem tag para exportar</AlertTitle>
              <AlertDescription>
                Eles aparecem quando a classificação responde "nenhuma destas" ou propõe uma tag
                nova, com descrição ou tag ideal.
              </AlertDescription>
            </Alert>
          ) : (
            <>
              <PathField
                label="Pasta do CSV"
                description="O arquivo sai com a data e a hora no nome e nunca substitui outro."
                kind="folder"
                field={folder}
              />
              <div className="flex flex-col items-start gap-2">
                <Button
                  disabled={!folder.value || exportGroups.isPending}
                  onClick={runExport}
                  variant="outline"
                >
                  {exportGroups.isPending && <Spinner />}
                  Exportar os grupos sem tag
                </Button>
                {overview && (
                  <p className="text-sm text-muted-foreground">
                    {formatCount(overview.exportable, 'grupo entra', 'grupos entram')} no CSV. Na
                    coluna manual_group, dê o mesmo nome às linhas que você juntaria; a linha em
                    branco fica fora da medição.
                  </p>
                )}
                {exportGroups.data && (
                  <p className="text-sm">
                    {formatCount(exportGroups.data.groups, 'grupo gravado', 'grupos gravados')} em{' '}
                    <span className="font-mono break-all">{exportGroups.data.path}</span>
                  </p>
                )}
              </div>
            </>
          )}
          {exportGroups.error && (
            <Alert variant="destructive">
              <AlertTitle>Não foi possível exportar</AlertTitle>
              <AlertDescription>{exportGroups.error.message}</AlertDescription>
            </Alert>
          )}
        </section>

        <Separator />

        {/* Medir */}
        <section className="flex flex-col gap-3">
          <h3 className="text-sm font-medium">2. Medir com o CSV preenchido</h3>
          <FieldGroup>
            <PathField
              label="CSV preenchido"
              description="O arquivo exportado acima, com a coluna manual_group preenchida."
              kind="file"
              extension="csv"
              field={csv}
            />
            <Field>
              <FieldLabel htmlFor="discovery-models">Modelos de embedding</FieldLabel>
              <Input
                id="discovery-models"
                value={models}
                placeholder="nomic-embed-text-v1.5, bge-m3"
                onChange={(event) => setTypedModels(event.target.value)}
              />
              <FieldDescription>
                Os nomes no servidor local, separados por vírgula. Cada modelo é medido com a
                descrição, com a tag ideal e com as duas juntas.
              </FieldDescription>
            </Field>
          </FieldGroup>
          <div className="flex flex-col items-start gap-2">
            <Button
              disabled={!csv.value || start.isPending}
              onClick={() =>
                start.mutate({ csv_path: csv.value as string, models: parseModels(models) })
              }
            >
              {start.isPending && <Spinner />}
              Medir
            </Button>
            {job && <p className="text-sm text-muted-foreground">{QUEUE_NOTE}</p>}
          </div>
          {start.error && (
            <Alert variant="destructive">
              <AlertTitle>Não foi possível começar a medição</AlertTitle>
              <AlertDescription>{start.error.message}</AlertDescription>
            </Alert>
          )}
        </section>

        {/* Resultado */}
        <DiscoveryResults startedRunId={start.data?.id ?? null} />
      </CardContent>
    </Card>
  )
}
