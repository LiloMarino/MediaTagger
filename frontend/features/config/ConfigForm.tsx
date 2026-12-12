import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { Controller, useForm } from 'react-hook-form'
import { useNavigate } from 'react-router'
import { z } from 'zod'

import { type AppConfig, type ConfigResponse, useModels, useSaveConfig } from '@/shared/api/config'
import { useLibraryTags } from '@/shared/api/library'
import { InfoHint } from '@/shared/components/InfoHint'
import { Alert, AlertDescription } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'
import { Combobox } from '@/shared/components/ui/combobox'
import {
  Field,
  FieldDescription,
  FieldError,
  FieldGroup,
  FieldLabel,
} from '@/shared/components/ui/field'
import { Input } from '@/shared/components/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/shared/components/ui/select'
import { Spinner } from '@/shared/components/ui/spinner'
import { Textarea } from '@/shared/components/ui/textarea'

import { PathField } from './PathField'

// O schema satisfaz o tipo da API: se o contrato mudar, o tsc acusa aqui.
const configSchema = z.object({
  digikam: z.object({ database: z.string().trim() }),
  paths: z.object({
    inbox: z.string().trim(),
    library: z.string().trim(),
    duplicates: z.string().trim(),
    rejected: z.string().trim(),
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
  events: z.object({
    branch: z.custom<AppConfig['events']['branch']>(),
    gap_hours: z
      .number({ error: 'Informe um número.' })
      .positive('O intervalo precisa ser maior que 0.'),
    min_photos: z
      .number({ error: 'Informe um número.' })
      .int('Informe um número inteiro.')
      .min(2, 'O mínimo é 2 fotos.'),
  }),
  // Os limites do último lote: a tela Classificação os edita, o formulário os devolve como vieram.
  classification: z.custom<AppConfig['classification']>(),
}) satisfies z.ZodType<AppConfig>

// O valor vazio de model.name é "o modelo que o servidor tem carregado".
const USE_LOADED_MODEL_LABEL = 'Usar o modelo carregado no servidor'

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

  // Só as tags com filhos servem de ramo de eventos: os filhos são os tipos.
  const hasDatabase = config.digikam.database !== ''
  const libraryTags = useLibraryTags(hasDatabase)
  const branchOptions = (libraryTags.data ?? [])
    .filter((tag) => tag.has_children)
    .map((tag) => tag.path)

  const modelNames = models.data?.models ?? []
  const modelOptions = [
    { value: '', label: USE_LOADED_MODEL_LABEL },
    ...modelNames.map((name) => ({ value: name, label: name })),
  ]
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
            <Controller
              name="paths.rejected"
              control={control}
              render={({ field }) => (
                <PathField
                  label="Pasta de rejeitadas"
                  description="Para onde vão as fotos que você rejeita na Revisão quando aplica. Vazia, elas ficam na entrada. Precisa ficar fora da pasta de entrada, da Biblioteca e da coleção do digiKam."
                  kind="folder"
                  value={field.value}
                  onChange={field.onChange}
                  error={errors.paths?.rejected?.message}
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
          <CardDescription>
            O servidor local que sugere as tags (LM Studio, Ollama…).
          </CardDescription>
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
                      items={modelOptions}
                      value={
                        field.value === '' || modelNames.includes(field.value) ? field.value : null
                      }
                      onValueChange={(name) => field.onChange(name ?? '')}
                    >
                      <SelectTrigger className="flex-1" aria-label="Modelo">
                        <SelectValue placeholder="Escolha um modelo" />
                      </SelectTrigger>
                      <SelectContent>
                        {modelOptions.map((option) => (
                          <SelectItem key={option.value} value={option.value}>
                            {option.label}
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
                <FieldDescription>
                  Com a primeira opção, o app usa o modelo que estiver carregado no servidor. Um
                  modelo fixado da lista que não esteja carregado é carregado pelo servidor na
                  primeira chamada, e o que estava na memória pode sair.
                </FieldDescription>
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
                  Esse número só aponta os candidatos: cada par apontado é conferido pedaço a pedaço
                  nas miniaturas, e só vira duplicata se passar. Duas fotos seguidas da mesma cena
                  (rajada) não contam como duplicata.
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

      {/* Eventos */}
      <Card>
        <CardHeader>
          <CardTitle>Eventos</CardTitle>
          <CardDescription>
            Como as fotos seguidas no tempo viram um evento, e onde ficam os tipos de evento.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <FieldGroup>
            <Field>
              <div className="flex items-center gap-1.5">
                <FieldLabel htmlFor="events-branch">Ramo dos eventos</FieldLabel>
                <InfoHint>
                  <p>
                    É a tag do digiKam cujos filhos são os tipos de evento que já existem. Com o
                    ramo Evento e os filhos Natal e Aniversário, o modelo escolhe entre Natal,
                    Aniversário ou propõe um tipo novo.
                  </p>
                  <p>Sem ramo escolhido, a etapa de eventos não roda.</p>
                </InfoHint>
              </div>
              <Controller
                name="events.branch"
                control={control}
                render={({ field }) => (
                  <Combobox
                    id="events-branch"
                    items={branchOptions}
                    value={field.value}
                    onValueChange={field.onChange}
                    placeholder="Busque uma tag"
                    emptyText="Nenhuma tag com filhos encontrada."
                    disabled={!hasDatabase || libraryTags.isError}
                  />
                )}
              />
              {!hasDatabase ? (
                <FieldDescription>
                  Escolha e salve o banco do digiKam para listar as tags.
                </FieldDescription>
              ) : libraryTags.isError ? (
                <FieldDescription>{libraryTags.error.message}</FieldDescription>
              ) : (
                <FieldDescription>
                  Só aparecem as tags que têm filhos. Os filhos do ramo são os tipos de evento.
                </FieldDescription>
              )}
            </Field>

            <Field data-invalid={errors.events?.gap_hours ? true : undefined}>
              <div className="flex items-center gap-1.5">
                <FieldLabel htmlFor="events-gap-hours">Intervalo entre eventos (horas)</FieldLabel>
                <InfoHint>
                  <p>
                    Duas fotos seguidas no tempo ficam no mesmo evento se o intervalo entre elas for
                    de até este tanto de horas; um intervalo maior abre outro evento.
                  </p>
                  <p>
                    Com 3 horas, fotos às 19h, 20h e 22h30 são um evento só (a maior pausa é de
                    2h30); a próxima, à 1h30 do dia seguinte, abre outro evento.
                  </p>
                </InfoHint>
              </div>
              <Input
                id="events-gap-hours"
                type="number"
                step="any"
                className="w-32"
                aria-invalid={errors.events?.gap_hours ? true : undefined}
                {...register('events.gap_hours', { valueAsNumber: true })}
              />
              <FieldError>{errors.events?.gap_hours?.message}</FieldError>
            </Field>

            <Field data-invalid={errors.events?.min_photos ? true : undefined}>
              <div className="flex items-center gap-1.5">
                <FieldLabel htmlFor="events-min-photos">Mínimo de fotos por evento</FieldLabel>
                <InfoHint>
                  <p>
                    Um grupo de fotos seguidas só vira evento se tiver pelo menos este tanto de
                    fotos; com menos, as fotos ficam avulsas, sem pergunta ao modelo.
                  </p>
                  <p>Com 5, um grupo de 4 fotos fica avulso e um de 5 vira evento.</p>
                </InfoHint>
              </div>
              <Input
                id="events-min-photos"
                type="number"
                className="w-32"
                aria-invalid={errors.events?.min_photos ? true : undefined}
                {...register('events.min_photos', { valueAsNumber: true })}
              />
              <FieldError>{errors.events?.min_photos?.message}</FieldError>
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
