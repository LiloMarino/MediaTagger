import { Link } from 'react-router'

import { useClassifyTestPhoto } from '@/api/classify'
import { useConfig } from '@/api/config'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardAction,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Spinner } from '@/components/ui/spinner'

import { ClassificationResult } from './ClassificationResult'
import { PhotoDropZone } from './PhotoDropZone'

export function TestPage() {
  const { data: config } = useConfig()
  const classify = useClassifyTestPhoto()

  return (
    <div className="flex flex-col gap-4">
      {/* Cabeçalho */}
      <div className="flex flex-col gap-1">
        <h1 className="font-heading text-xl font-semibold">Testar</h1>
        <p className="text-sm text-muted-foreground">
          Classifique uma foto para conferir o modelo e o prompt antes de um lote.
        </p>
      </div>

      {/* Modelo e prompt em uso */}
      {config && (
        <Card size="sm">
          <CardHeader>
            <CardTitle>Modelo: {config.config.model.name || 'nenhum'}</CardTitle>
            <CardDescription className="line-clamp-2">
              Prompt: {config.config.model.prompt}
            </CardDescription>
            <CardAction>
              <Button variant="link" nativeButton={false} render={<Link to="/config" />}>
                Mudar na Configuração
              </Button>
            </CardAction>
          </CardHeader>
        </Card>
      )}

      {/* Foto */}
      <PhotoDropZone disabled={classify.isPending} onPhoto={(file) => classify.mutate(file)} />

      {classify.isPending && (
        <p className="flex items-center gap-2 text-sm text-muted-foreground">
          <Spinner />
          Classificando. Se o servidor estiver carregando o modelo, pode levar alguns minutos.
        </p>
      )}
      {classify.error && (
        <Alert variant="destructive">
          <AlertTitle>Não foi possível classificar a foto</AlertTitle>
          <AlertDescription>{classify.error.message}</AlertDescription>
        </Alert>
      )}
      {classify.data && !classify.isPending && <ClassificationResult result={classify.data} />}
    </div>
  )
}
