import type { ConfigResponse } from '@/shared/api/config'
import { useModels } from '@/shared/api/config'
import { type ConfigCodec, numberCodec, textCodec, useConfigField } from '@/shared/api/configField'
import { ConfigFieldHeader } from '@/shared/components/ConfigFieldHeader'
import { ConfigNumberField } from '@/shared/components/ConfigNumberField'
import { ConfigTextField } from '@/shared/components/ConfigTextField'
import { Alert, AlertDescription } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import { Field, FieldDescription, FieldGroup } from '@/shared/components/ui/field'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/shared/components/ui/select'
import { Spinner } from '@/shared/components/ui/spinner'

// O valor vazio de model.name é "o modelo que o servidor tem carregado".
const USE_LOADED_MODEL_LABEL = 'Usar o modelo carregado no servidor'

const addressCodec: ConfigCodec<string, string> = {
  ...textCodec,
  validate: (draft) =>
    /^https?:\/\/\S+$/.test(draft.trim())
      ? null
      : 'Informe um endereço que comece com http:// ou https://',
}

const promptCodec: ConfigCodec<string, string> = {
  ...textCodec,
  validate: (draft) => (draft.trim() === '' ? 'O prompt não pode ficar vazio.' : null),
}

type ModelFieldsProps = {
  model: ConfigResponse['config']['model']
  defaultPrompt: ConfigResponse['default_prompt']
}

// O servidor do modelo de visão e o que se manda a ele; vale para o lote, a foto avulsa e a medição.
export function ModelFields({ model, defaultPrompt }: ModelFieldsProps) {
  const baseUrl = useConfigField('model.base_url', model.base_url, addressCodec)
  const name = useConfigField('model.name', model.name)
  const maxSide = useConfigField('model.max_side', model.max_side, numberCodec)
  const prompt = useConfigField('model.prompt', model.prompt, promptCodec)
  const timeout = useConfigField('model.timeout_seconds', model.timeout_seconds, numberCodec)

  // A lista vem do endereço já salvo: é o que o backend consulta.
  const models = useModels(model.base_url)
  const modelNames = models.data?.models ?? []
  const modelOptions = [
    { value: '', label: USE_LOADED_MODEL_LABEL },
    ...modelNames.map((option) => ({ value: option, label: option })),
  ]
  const modelsError = models.data?.error ?? models.error?.message

  return (
    <FieldGroup>
      <ConfigTextField
        id="model-base-url"
        label="Endereço do servidor"
        description="O servidor local que sugere as tags (LM Studio, Ollama…)."
        field={baseUrl}
      />

      <Field>
        <ConfigFieldHeader label="Modelo" status={name.status} />
        <div className="flex gap-2">
          <Select
            items={modelOptions}
            value={name.draft === '' || modelNames.includes(name.draft) ? name.draft : null}
            onValueChange={(chosen) => name.change(chosen ?? '')}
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
          <Button type="button" variant="outline" onClick={() => void models.refetch()}>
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
            Com a primeira opção, o app usa o modelo que estiver carregado no servidor. Um modelo
            fixado da lista que não esteja carregado é carregado pelo servidor na primeira chamada,
            e o que estava na memória pode sair.
          </FieldDescription>
        )}
      </Field>

      <ConfigNumberField
        id="model-max-side"
        label="Lado maior da imagem (pixels)"
        description="A foto é reduzida a esse tamanho antes de ir ao modelo; uma foto menor não é ampliada. Mais pixels dão mais detalhe e deixam cada resposta mais lenta."
        field={maxSide}
      />

      <div className="flex flex-col gap-2">
        <ConfigTextField
          id="model-prompt"
          label="Prompt"
          description="A instrução que acompanha a foto. A lista de tags da árvore do digiKam segue na mesma mensagem, montada pelo app."
          field={prompt}
          rows={6}
        />
        <div>
          <Button type="button" variant="outline" onClick={() => prompt.change(defaultPrompt)}>
            Voltar ao prompt padrão
          </Button>
        </div>
      </div>

      <ConfigNumberField
        id="model-timeout"
        label="Tempo limite de cada resposta (segundos)"
        description="Passado esse tempo sem resposta do servidor, a foto conta como falha."
        field={timeout}
      />
    </FieldGroup>
  )
}
