import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { Controller, useForm } from 'react-hook-form'
import { useNavigate } from 'react-router'
import { z } from 'zod'

import { type AppConfig, type ConfigResponse, useModels, useSaveConfig } from '@/api/config'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from '@/components/ui/field'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Spinner } from '@/components/ui/spinner'

import { PathField } from './PathField'

// O schema satisfaz o tipo da API: se o contrato mudar, o tsc acusa aqui.
const configSchema = z.object({
  digikam: z.object({ database: z.string().trim() }),
  paths: z.object({ inbox: z.string().trim(), library: z.string().trim() }),
  model: z.object({
    base_url: z
      .string()
      .trim()
      .regex(/^https?:\/\/\S+$/, 'Informe um endereço que comece com http:// ou https://'),
    name: z.string(),
  }),
}) satisfies z.ZodType<AppConfig>

type ConfigFormProps = {
  config: AppConfig
  libraryOptions: ConfigResponse['library_options']
}

export function ConfigForm({ config, libraryOptions }: ConfigFormProps) {
  const navigate = useNavigate()
  const save = useSaveConfig()
  const [modelsUrl, setModelsUrl] = useState(config.model.base_url)
  const models = useModels(modelsUrl)

  const { register, control, handleSubmit, getValues, formState } = useForm<AppConfig>({
    resolver: zodResolver(configSchema),
    values: config,
  })
  const { errors } = formState

  const modelNames = models.data?.models ?? []
  const modelsError = models.data?.error ?? models.error?.message

  // O endereço digitado é o que o backend consulta: vale o valor atual do campo.
  function refreshModels() {
    const url = getValues('model.base_url').trim()
    if (url === modelsUrl) void models.refetch()
    else setModelsUrl(url)
  }

  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={handleSubmit((values) =>
        save.mutate(values, { onSuccess: () => navigate('/diagnostics') }),
      )}
    >
      {/* digiKam */}
      <Card>
        <CardHeader>
          <CardTitle>digiKam</CardTitle>
          <CardDescription>O banco da coleção, lido só para consulta.</CardDescription>
        </CardHeader>
        <CardContent>
          <Controller
            name="digikam.database"
            control={control}
            render={({ field }) => (
              <PathField
                label="Banco do digiKam"
                description="O arquivo digikam4.db."
                kind="file"
                extension=".db"
                value={field.value}
                onChange={field.onChange}
                error={errors.digikam?.database?.message}
              />
            )}
          />
        </CardContent>
      </Card>

      {/* Pastas */}
      <Card>
        <CardHeader>
          <CardTitle>Pastas</CardTitle>
          <CardDescription>De onde a mídia sai e para onde ela vai.</CardDescription>
        </CardHeader>
        <CardContent>
          <FieldGroup>
            <Controller
              name="paths.inbox"
              control={control}
              render={({ field }) => (
                <PathField
                  label="Pasta de entrada"
                  description="Onde chega a mídia nova, fora da coleção do digiKam."
                  kind="folder"
                  value={field.value}
                  onChange={field.onChange}
                  error={errors.paths?.inbox?.message}
                />
              )}
            />
            <Controller
              name="paths.library"
              control={control}
              render={({ field }) => (
                <PathField
                  label="Biblioteca"
                  description={
                    libraryOptions.length > 1
                      ? 'A pasta da coleção do digiKam, com uma subpasta por ano. O banco tem mais de uma raiz de coleção: escolha uma.'
                      : 'A pasta da coleção do digiKam, com uma subpasta por ano.'
                  }
                  kind="folder"
                  value={field.value}
                  onChange={field.onChange}
                  options={libraryOptions.length > 1 ? libraryOptions : undefined}
                  error={errors.paths?.library?.message}
                />
              )}
            />
          </FieldGroup>
        </CardContent>
      </Card>

      {/* Modelo */}
      <Card>
        <CardHeader>
          <CardTitle>Modelo de visão</CardTitle>
          <CardDescription>O servidor local que sugere as tags (LM Studio, Ollama…).</CardDescription>
        </CardHeader>
        <CardContent>
          <FieldGroup>
            <Field data-invalid={errors.model?.base_url ? true : undefined}>
              <FieldLabel htmlFor="model-base-url">Endereço do servidor</FieldLabel>
              <Input
                id="model-base-url"
                aria-invalid={errors.model?.base_url ? true : undefined}
                {...register('model.base_url', {
                  onBlur: (event) => setModelsUrl(event.target.value.trim()),
                })}
              />
              <FieldError>{errors.model?.base_url?.message}</FieldError>
            </Field>

            <Field>
              <FieldLabel>Modelo</FieldLabel>
              <div className="flex gap-2">
                <Controller
                  name="model.name"
                  control={control}
                  render={({ field }) => (
                    <Select
                      value={modelNames.includes(field.value) ? field.value : null}
                      onValueChange={(name) => field.onChange(name ?? '')}
                      disabled={modelNames.length === 0}
                    >
                      <SelectTrigger className="flex-1" aria-label="Modelo">
                        <SelectValue placeholder="Escolha um modelo" />
                      </SelectTrigger>
                      <SelectContent>
                        {modelNames.map((name) => (
                          <SelectItem key={name} value={name}>
                            {name}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  )}
                />
                <Button type="button" variant="outline" onClick={refreshModels}>
                  {models.isFetching && <Spinner />}
                  Atualizar lista
                </Button>
              </div>
              {modelsError ? (
                <Alert variant="destructive">
                  <AlertDescription>
                    {modelsError} Abra o servidor do modelo e clique em Atualizar lista.
                  </AlertDescription>
                </Alert>
              ) : (
                <FieldDescription>A lista vem do servidor do modelo.</FieldDescription>
              )}
            </Field>
          </FieldGroup>
        </CardContent>
      </Card>

      {/* Ações */}
      {save.error && (
        <Alert variant="destructive">
          <AlertDescription>{save.error.message}</AlertDescription>
        </Alert>
      )}
      <div>
        <Button type="submit" disabled={save.isPending}>
          {save.isPending && <Spinner />}
          Salvar
        </Button>
      </div>
    </form>
  )
}
