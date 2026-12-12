import { MODEL_SOURCE_LABELS, useModelInUse } from '@/shared/api/config'
import { Alert, AlertDescription } from '@/shared/components/ui/alert'
import { Badge } from '@/shared/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/shared/components/ui/card'

// O modelo que a próxima chamada vai usar; o Avançado, acima das abas, os muda.
export function ModelInUseCard() {
  const model = useModelInUse()

  return (
    <Card size="sm">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          {model.data ? (
            <>
              Modelo: {model.data.name}
              <Badge variant="secondary">{MODEL_SOURCE_LABELS[model.data.source]}</Badge>
            </>
          ) : (
            'Modelo'
          )}
        </CardTitle>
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
