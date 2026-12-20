import { CalendarNote } from '@/shared/components/CalendarNote'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Badge } from '@/shared/components/ui/badge'
import { Card, CardContent } from '@/shared/components/ui/card'

import type { ClassifyTestResponse } from './api'

type ClassificationResultProps = {
  result: ClassifyTestResponse
}

export function ClassificationResult({ result }: ClassificationResultProps) {
  const { outcome } = result

  return (
    <Card>
      <CardContent className="flex flex-col gap-4 sm:flex-row">
        {/* A imagem que o modelo viu */}
        <img
          src={result.preview}
          alt="A foto reduzida, como o modelo a viu"
          className="max-h-80 w-fit max-w-full self-start rounded-lg border object-contain"
        />

        {/* Resposta do modelo */}
        <div className="flex min-w-0 flex-1 flex-col gap-3">
          {outcome.kind === 'suggestion' ? (
            <>
              <div className="flex flex-wrap gap-1.5">
                {outcome.tag && <Badge variant="secondary">{outcome.tag}</Badge>}
                {outcome.new_tag && (
                  <Badge variant="outline">
                    Tag nova: {outcome.new_tag.branch}/{outcome.new_tag.name}
                  </Badge>
                )}
                {!outcome.tag && !outcome.new_tag && (
                  <Badge variant="outline">Nenhuma destas</Badge>
                )}
              </div>
              {outcome.description && <p className="text-sm">{outcome.description}</p>}
              {outcome.ideal_tag && (
                <p className="text-sm text-muted-foreground">Tag ideal: {outcome.ideal_tag}</p>
              )}
              <CalendarNote calendar={outcome.calendar} />
            </>
          ) : (
            <Alert variant="destructive">
              <AlertTitle>A resposta não serve: {outcome.reason}</AlertTitle>
              <AlertDescription>
                {outcome.raw_text ? (
                  <pre className="max-h-60 overflow-auto font-mono text-xs whitespace-pre-wrap">
                    {outcome.raw_text}
                  </pre>
                ) : (
                  'O servidor não devolveu texto.'
                )}
              </AlertDescription>
            </Alert>
          )}
          <p className="text-sm text-muted-foreground">
            {result.model} respondeu em {result.seconds.toFixed(1)} s.
          </p>
        </div>
      </CardContent>
    </Card>
  )
}
