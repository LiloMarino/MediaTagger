import { type ModelInUse, useConfig, useModelInUse } from '@/shared/api/config'
import { Alert, AlertDescription } from '@/shared/components/ui/alert'
import { Badge } from '@/shared/components/ui/badge'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'

const SOURCE_LABELS: Record<ModelInUse['source'], string> = {
  loaded: 'carregado no servidor',
  pinned: 'fixado na configuração',
}

// O modelo e o prompt que a próxima chamada vai usar; o Avançado, acima das abas, os muda.
export function ModelInUseCard() {
  const { data: config } = useConfig()
  const model = useModelInUse()
  if (!config) return null

  return (
    <Card size="sm">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          {model.data ? (
            <>
              Modelo: {model.data.name}
              <Badge variant="secondary">{SOURCE_LABELS[model.data.source]}</Badge>
            </>
          ) : (
            'Modelo'
          )}
        </CardTitle>
        <CardDescription className="line-clamp-2">
          Prompt: {config.config.model.prompt}
        </CardDescription>
      </CardHeader>
      {model.error && (
        <CardContent>
          <Alert variant="destructive">
            <AlertDescription>{model.error.message}</AlertDescription>
          </Alert>
        </CardContent>
      )}
    </Card>
  )
}
