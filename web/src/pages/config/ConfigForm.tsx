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
import { Textarea } from '@/components/ui/textarea'
import { InfoHint } from '@/pages/InfoHint'

import { PathField } from './PathField'

// O schema satisfaz o tipo da API: se o contrato mudar, o tsc acusa aqui.
const configSchema = z.object({
  digikam: z.object({ database: z.string().trim() }),
  paths: z.object({
    inbox: z.string().trim(),
    library: z.string().trim(),
    duplicates: z.string().trim(),
  }),
  model: z.object({
    base_url: z
      .string()
      .trim()
      .regex(/^https?:\/\/\S+$/, 'Informe um endereço que comece com http:// ou https://'),
    name: z.string(),
    max_side: z
      .number({ error: 'Informe um número.' })
      .int('Informe um número inteiro.')
      .min(64, 'O mínimo é 64 pixels.')
      .max(4096, 'O máximo é 4096 pixels.'),
    prompt: z.string().trim().min(1, 'O prompt não pode ficar vazio.'),
    // Só o arquivo de configuração edita; o formulário a devolve como veio.
    timeout_seconds: z.number(),
  }),
  duplicates: z.object({
    phash_limit: z
      .number({ error: 'Informe um número.' })
      .int('Informe um número inteiro.')
      .min(0, 'O mínimo é 0 bits.')
      .max(64, 'O máximo é 64 bits.'),
  }),
  // Os limites do último lote: a tela Classificação os edita, o formulário os devolve como vieram.
  classification: z.custom<AppConfig['classification']>(),
}) satisfies z.ZodType<AppConfig>

type ConfigFormProps = {
  config: AppConfig
  libraryOptions: ConfigResponse['library_options']
  defaultPrompt: ConfigResponse['default_prompt']
}

export function ConfigForm({ config, libraryOptions, defaultPrompt }: ConfigFormProps) {
  const navigate = useNavigate()
  const save = useSaveConfig()
  const [modelsUrl, setModelsUrl] = useState(config.model.base_url)
  const models = useModels(modelsUrl)

  const { register, control, handleSubmit, getValues, setValue, formState } = useForm<AppConfig>({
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
            <Controller
              name="paths.duplicates"
              control={control}
              render={({ field }) => (
                <PathField
                  label="Pasta de duplicatas"
                  description="Para onde vão as duplicatas que você confirma na tela Duplicatas. Precisa ficar fora da pasta de entrada, da Biblioteca e da coleção do digiKam."
                  kind="folder"
                  value={field.value}
                  onChange={field.onChange}
                  error={errors.paths?.duplicates?.message}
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

            <Field data-invalid={errors.model?.max_side ? true : undefined}>
              <FieldLabel htmlFor="model-max-side">Lado maior da imagem (pixels)</FieldLabel>
              <Input
                id="model-max-side"
                type="number"
                className="w-32"
                aria-invalid={errors.model?.max_side ? true : undefined}
                {...register('model.max_side', { valueAsNumber: true })}
              />
              {errors.model?.max_side ? (
                <FieldError>{errors.model.max_side.message}</FieldError>
              ) : (
                <FieldDescription>
                  A foto é reduzida a esse tamanho antes de ir ao modelo; uma foto menor não é
                  ampliada. Mais pixels dão mais detalhe e deixam cada resposta mais lenta.
                </FieldDescription>
              )}
            </Field>

            <Field data-invalid={errors.model?.prompt ? true : undefined}>
              <FieldLabel htmlFor="model-prompt">Prompt</FieldLabel>
              <Textarea
                id="model-prompt"
                rows={6}
                aria-invalid={errors.model?.prompt ? true : undefined}
                {...register('model.prompt')}
              />
              {errors.model?.prompt ? (
                <FieldError>{errors.model.prompt.message}</FieldError>
              ) : (
                <FieldDescription>
                  A instrução que acompanha a foto. A lista de tags da árvore do digiKam segue na
                  mesma mensagem, montada pelo app.
                </FieldDescription>
              )}
              <div>
                <Button
                  type="button"
                  variant="outline"
                  onClick={() =>
                    setValue('model.prompt', defaultPrompt, {
                      shouldDirty: true,
                      shouldValidate: true,
                    })
                  }
                >
                  Voltar ao prompt padrão
                </Button>
              </div>
            </Field>
          </FieldGroup>
        </CardContent>
      </Card>

      {/* Duplicatas */}
      <Card>
        <CardHeader>
          <CardTitle>Duplicatas</CardTitle>
          <CardDescription>
            Como a Entrada reconhece a mesma foto recomprimida ou reduzida.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Field data-invalid={errors.duplicates?.phash_limit ? true : undefined}>
            <div className="flex items-center gap-1.5">
              <FieldLabel htmlFor="duplicates-phash-limit">
                Diferença máxima entre fotos parecidas (bits)
              </FieldLabel>
              <InfoHint>
                <p>
                  Cada foto ganha uma impressão digital de 64 bits que resume o desenho dela. Este
                  número é quantos desses 64 bits podem diferir para duas fotos contarem como a
                  mesma imagem.
                </p>
                <p>
                  Como ler, numa calibração com 6 fotos sintéticas: a mesma foto recomprimida ou
                  reduzida dá de 0 a 2; duas fotos seguidas da mesma cena, de 6 a 14; fotos
                  diferentes, de 28 a 38 (perto de 32 é o acaso).
                </p>
                <p>
                  Esse número só aponta os candidatos: cada par apontado é conferido pedaço a
                  pedaço nas miniaturas, e só vira duplicata se passar. Duas fotos seguidas da
                  mesma cena (rajada) não contam como duplicata.
                </p>
                <p>
                  Subir aponta mais candidatos para a conferência. Descer deixa escapar a cópia
                  muito alterada. Em 0, só conta a impressão digital idêntica.
                </p>
              </InfoHint>
            </div>
            <Input
              id="duplicates-phash-limit"
              type="number"
              className="w-32"
              aria-invalid={errors.duplicates?.phash_limit ? true : undefined}
              {...register('duplicates.phash_limit', { valueAsNumber: true })}
            />
            {errors.duplicates?.phash_limit ? (
              <FieldError>{errors.duplicates.phash_limit.message}</FieldError>
            ) : (
              <FieldDescription>
                De 0 a 64. Duas fotos cujas impressões digitais diferem em até esse número de bits
                contam como a mesma imagem, contra a Biblioteca ou dentro da entrada.
              </FieldDescription>
            )}
          </Field>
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
