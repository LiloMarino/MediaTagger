import { CountRow } from '@/shared/components/CountRow'
import { InfoHint } from '@/shared/components/InfoHint'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'
import { Spinner } from '@/shared/components/ui/spinner'
import { formatProportion } from '@/shared/lib/format'

import { useApplyCheck } from './api'

// Confere no digiKam as fotos que a última aplicação levou para a Biblioteca.
export function CheckSection() {
  const check = useApplyCheck()
  const result = check.data

  return (
    <Card>
      <CardHeader>
        <CardTitle>Conferir no digiKam</CardTitle>
        <CardDescription>
          Lê o banco do digiKam e confere se cada foto levada para a Biblioteca já apareceu lá, com
          as tags do sidecar.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4 text-sm">
        {/* Ação */}
        <div>
          <Button disabled={check.isPending} onClick={() => check.mutate()}>
            {check.isPending && <Spinner />}
            Conferir no digiKam
          </Button>
        </div>

        {/* Erro */}
        {check.error && (
          <Alert variant="destructive">
            <AlertTitle>Não foi possível conferir</AlertTitle>
            <AlertDescription>{check.error.message}</AlertDescription>
          </Alert>
        )}

        {/* Resultado */}
        {result && result.checked === 0 && (
          <p className="text-muted-foreground">
            A última aplicação não levou nenhuma foto para a Biblioteca.
          </p>
        )}
        {result && result.checked > 0 && (
          <>
            <CountRow
              label="Já no digiKam, com as tags"
              count={result.ok}
              of={result.checked}
              hint={
                <p>
                  Fotos levadas para a Biblioteca que o digiKam já tem, com todas as tags do
                  sidecar. Exemplo: 38 de 40 (95%) quer dizer que 38 das 40 fotos estão certas; as
                  outras 2 aparecem nas listas abaixo.
                </p>
              }
            />
            {result.not_found.length > 0 && (
              <div className="flex flex-col gap-2">
                <p className="flex items-center gap-1.5 font-medium">
                  Ainda não apareceram no digiKam:{' '}
                  {formatProportion(result.not_found.length, result.checked)}
                  <InfoHint>
                    <p>
                      O digiKam só vê uma foto nova depois de varrer a pasta. No digiKam, use
                      &quot;Procurar itens novos&quot; e confira de novo.
                    </p>
                  </InfoHint>
                </p>
                <ul className="flex max-h-64 flex-col gap-1 overflow-y-auto rounded-lg border p-2">
                  {result.not_found.map((relative) => (
                    <li key={relative} className="break-all">
                      {relative}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {result.missing_tags.length > 0 && (
              <div className="flex flex-col gap-2">
                <p className="flex items-center gap-1.5 font-medium">
                  Apareceram sem alguma tag:{' '}
                  {formatProportion(result.missing_tags.length, result.checked)}
                  <InfoHint>
                    <p>
                      O digiKam tem a foto, mas não tem alguma tag que o sidecar tem. Ele importa as
                      tags de um sidecar só na primeira leitura da foto: confira a configuração de
                      leitura de sidecars do digiKam.
                    </p>
                  </InfoHint>
                </p>
                <ul className="flex max-h-64 flex-col gap-1 overflow-y-auto rounded-lg border p-2">
                  {result.missing_tags.map((item) => (
                    <li key={item.relative_path} className="flex flex-col">
                      <span className="break-all">{item.relative_path}</span>
                      <span className="text-muted-foreground">sem: {item.tags.join(', ')}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </>
        )}
      </CardContent>
    </Card>
  )
}
