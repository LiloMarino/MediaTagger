import { type AppConfig, MODEL_SOURCE_LABELS, useModelInUse } from '@/shared/api/config'
import { useConfigField } from '@/shared/api/configField'
import { ConfigTextField } from '@/shared/components/ConfigTextField'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import { Spinner } from '@/shared/components/ui/spinner'

import { SetupStepFrame } from './SetupStepFrame'

type ModelStepProps = {
  baseUrl: AppConfig['model']['base_url']
}

// Passo 1: o servidor do modelo responde e qual modelo está carregado. Sem resposta, o passo
// ensina a abrir o LM Studio e deixa avançar: o resto do fluxo não usa o modelo.
export function ModelStep({ baseUrl }: ModelStepProps) {
  const field = useConfigField('model.base_url', baseUrl)
  const model = useModelInUse()

  return (
    <SetupStepFrame
      step="model"
      title="O modelo"
      description="O modelo que sugere as tags roda na sua máquina, num servidor local. Nenhuma foto sai do computador."
    >
      {/* Estado do servidor */}
      {model.isFetching && (
        <p className="flex items-center gap-2 text-sm text-muted-foreground">
          <Spinner />
          Procurando o servidor do modelo.
        </p>
      )}
      {!model.isFetching && model.data && (
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <Badge variant="success">ok</Badge>
          <span>
            O servidor responde. Modelo: <span className="font-medium">{model.data.name}</span>
          </span>
          <Badge variant="secondary">{MODEL_SOURCE_LABELS[model.data.source]}</Badge>
        </div>
      )}
      {!model.isFetching && model.error && (
        <Alert variant="warning">
          <AlertTitle>O servidor do modelo não respondeu</AlertTitle>
          <AlertDescription>
            <p>{model.error.message}</p>
            <ol className="my-3 list-decimal pl-5">
              <li>Abra o LM Studio.</li>
              <li>Carregue um modelo de visão, um que aceite imagens.</li>
              <li>Ligue o servidor local, na aba Developer.</li>
            </ol>
            <p>
              Dá para avançar sem o modelo: a Entrada e as Duplicatas não o usam. A Classificação
              vai pedir um modelo carregado.
            </p>
          </AlertDescription>
        </Alert>
      )}

      {/* Endereço e nova tentativa */}
      <ConfigTextField
        id="setup-model-url"
        label="Endereço do servidor"
        description="O padrão do LM Studio é http://localhost:1234/v1."
        field={field}
      />
      <div>
        <Button variant="outline" disabled={model.isFetching} onClick={() => void model.refetch()}>
          Testar de novo
        </Button>
      </div>
    </SetupStepFrame>
  )
}
