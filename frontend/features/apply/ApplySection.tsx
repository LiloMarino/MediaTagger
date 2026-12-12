import { Link } from 'react-router'

import { CountRow } from '@/shared/components/CountRow'
import { InfoHint } from '@/shared/components/InfoHint'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'
import { Skeleton } from '@/shared/components/ui/skeleton'
import { Spinner } from '@/shared/components/ui/spinner'
import { formatCount, formatProportion } from '@/shared/lib/format'

import { isApplyPreviewChanged, useApply, useApplyPreview } from './api'

type ApplySectionProps = {
  // Há um trabalho rodando: a prévia espera ele terminar.
  busy: boolean
}

export function ApplySection({ busy }: ApplySectionProps) {
  const { data: preview, error, isFetching } = useApplyPreview(!busy)
  const apply = useApply()

  const { sidecars, library } = preview ?? {}
  const toWrite = sidecars ? sidecars.to_create + sidecars.to_update : 0

  return (
    <Card>
      <CardHeader>
        <CardTitle>Aplicar a revisão</CardTitle>
        <CardDescription>
          Grava as tags aprovadas nos sidecars e leva cada foto decidida para o destino: as
          aprovadas para a pasta do ano na Biblioteca e as rejeitadas para a pasta de rejeitadas.
          Nenhum arquivo é sobrescrito, e o Histórico desfaz.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4 text-sm">
        {/* Erros da prévia e da execução */}
        {error && (
          <Alert variant="destructive">
            <AlertTitle>Não foi possível montar a prévia</AlertTitle>
            <AlertDescription>
              {error.message}
              <Button variant="link" nativeButton={false} render={<Link to="/diagnostics" />}>
                Abrir o Diagnóstico
              </Button>
              <Button variant="link" nativeButton={false} render={<Link to="/config" />}>
                Abrir a Configuração
              </Button>
            </AlertDescription>
          </Alert>
        )}
        {apply.error && (
          <Alert variant={isApplyPreviewChanged(apply.error) ? 'default' : 'destructive'}>
            <AlertTitle>
              {isApplyPreviewChanged(apply.error) ? 'A prévia mudou' : 'Não foi possível aplicar'}
            </AlertTitle>
            <AlertDescription>
              {apply.error.message}
              {isApplyPreviewChanged(apply.error) &&
                ' A prévia abaixo já é a nova: confira e confirme de novo.'}
            </AlertDescription>
          </Alert>
        )}
        {apply.isSuccess && !busy && (
          <Alert>
            <AlertTitle>Aplicação concluída</AlertTitle>
            <AlertDescription>
              O relatório e o botão de desfazer estão no Histórico.
              <Button variant="link" nativeButton={false} render={<Link to="/history" />}>
                Abrir o Histórico
              </Button>
            </AlertDescription>
          </Alert>
        )}

        {/* Prévia */}
        {!busy && !preview && !error && <Skeleton className="h-32 w-full" />}
        {!busy && preview && isFetching && <Skeleton className="h-32 w-full" />}
        {!busy && sidecars && library && !isFetching && (
          <>
            {/* Sidecars */}
            <div className="flex flex-col gap-2">
              <p className="font-medium">Sidecars</p>
              <CountRow
                label="Sidecars novos"
                count={sidecars.to_create}
                of={sidecars.approved}
                hint={
                  <p>
                    Fotos aprovadas com tag que ainda não têm sidecar: o arquivo nasce ao lado da
                    foto, já com o XMP que a foto tem embutido. Exemplo: 30 de 80 (38%) quer dizer
                    que 30 das 80 fotos aprovadas ganham um sidecar novo.
                  </p>
                }
              />
              <CountRow
                label="Sidecars que ganham tags"
                count={sidecars.to_update}
                of={sidecars.approved}
                hint={
                  <p>
                    Fotos cujo sidecar já existe mas ainda não tem todas as tags aprovadas. Só as
                    tags que faltam entram; o resto do sidecar fica como estava, e uma cópia dele é
                    guardada antes.
                  </p>
                }
              />
              <CountRow
                label="Já com todas as tags"
                count={sidecars.already_complete}
                of={sidecars.approved}
                hint={
                  <p>
                    Fotos cujo sidecar já tem todas as tags aprovadas. Elas não são gravadas de
                    novo, mas seguem para a Biblioteca.
                  </p>
                }
              />
              <CountRow
                label="Aprovadas sem tag"
                count={sidecars.without_tags}
                of={sidecars.approved}
                hint={
                  <p>
                    Fotos aprovadas sem nenhuma tag (o modelo não achou uma e ninguém escolheu).
                    Elas não ganham sidecar novo, e um sidecar antigo vai com a foto.
                  </p>
                }
              />
            </div>

            {/* Tags */}
            {sidecars.tags.length > 0 && (
              <div className="flex flex-col gap-2">
                <p className="flex items-center gap-1.5 font-medium">
                  Tags a gravar
                  <InfoHint>
                    <p>
                      Cada linha é uma tag e quantas das fotos a gravar a recebem. Exemplo: 12 de 40
                      (30%) quer dizer que 12 das 40 fotos ganham essa tag. &quot;nova&quot; marca a
                      tag que ainda não existe na árvore do digiKam: ela passa a existir quando o
                      digiKam ler o sidecar.
                    </p>
                  </InfoHint>
                </p>
                <ul className="flex max-h-64 flex-col gap-1 overflow-y-auto rounded-lg border p-2">
                  {sidecars.tags.map((entry) => (
                    <li key={entry.tag} className="flex items-center justify-between gap-4">
                      <span className="flex items-center gap-2 break-all">
                        {entry.tag}
                        {entry.is_new && <Badge variant="warning">nova</Badge>}
                      </span>
                      <span className="shrink-0 text-muted-foreground">
                        {formatProportion(entry.media_count, toWrite)}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {/* Biblioteca */}
            <div className="flex flex-col gap-2">
              <p className="font-medium">Biblioteca</p>
              <CountRow
                label="Vão para a Biblioteca"
                count={library.to_library}
                of={library.approved}
                hint={
                  <p>
                    Fotos aprovadas que chegam à pasta do ano (a data em que foram tiradas) dentro
                    de {library.library_folder}, com o nome que já têm. A foto com sidecar só sai da
                    entrada depois que o sidecar chega com todas as tags. Exemplo: 38 de 40 (95%)
                    quer dizer que 38 das 40 aprovadas vão; as outras 2 batem num nome que já existe
                    no destino.
                  </p>
                }
              />
              {library.years.length > 0 && (
                <ul className="flex flex-col gap-1 rounded-lg border p-2">
                  {library.years.map((entry) => (
                    <li key={entry.year} className="flex items-center justify-between gap-4">
                      <span>{entry.year}</span>
                      <span className="text-muted-foreground">
                        {formatProportion(entry.media_count, library.to_library)}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
              {library.without_date > 0 && (
                <p className="text-muted-foreground">
                  {formatCount(library.without_date, 'foto aprovada fica', 'fotos aprovadas ficam')}{' '}
                  na entrada: sem data para escolher a pasta do ano.
                </p>
              )}
              {library.rejected > 0 &&
                (library.rejected_folder ? (
                  <CountRow
                    label="Rejeitadas que vão para a pasta de rejeitadas"
                    count={library.to_rejected}
                    of={library.rejected}
                    hint={
                      <p>
                        Fotos que você rejeitou na Revisão. Elas vão para {library.rejected_folder},
                        com as subpastas que tinham na entrada. Exemplo: 5 de 6 (83%) quer dizer que
                        5 das 6 rejeitadas vão; a outra bate num nome que já existe no destino.
                      </p>
                    }
                  />
                ) : (
                  <p className="text-muted-foreground">
                    {formatCount(library.rejected, 'foto rejeitada fica', 'fotos rejeitadas ficam')}{' '}
                    na entrada: falta escolher a pasta de rejeitadas.
                    <Button variant="link" nativeButton={false} render={<Link to="/config" />}>
                      Abrir a Configuração
                    </Button>
                  </p>
                ))}
            </div>

            {/* Nomes que já existem no destino */}
            {library.collisions.length > 0 && (
              <div className="flex flex-col gap-2">
                <p className="flex items-center gap-1.5 font-medium">
                  Nomes que já existem no destino
                  <InfoHint>
                    <p>
                      Nenhum arquivo é sobrescrito. Se o destino tem a mesma foto (mesmo conteúdo),
                      ela vai para a pasta de duplicatas; se tem outro arquivo com o mesmo nome, ela
                      fica na entrada. Exemplo: 3 de 40 (8%) quer dizer que 3 das 40 fotos batem num
                      nome que já existe.
                    </p>
                  </InfoHint>
                </p>
                <ul className="flex max-h-64 flex-col gap-1 overflow-y-auto rounded-lg border p-2">
                  {library.collisions.map((collision) => (
                    <li key={collision.path} className="flex items-center justify-between gap-4">
                      <span className="break-all">{collision.relative}</span>
                      <Badge
                        variant={
                          collision.same_content && library.duplicates_folder
                            ? 'secondary'
                            : 'warning'
                        }
                      >
                        {collision.same_content
                          ? library.duplicates_folder
                            ? 'mesma foto: vai para as duplicatas'
                            : 'mesma foto: fica na entrada'
                          : 'outro arquivo: fica na entrada'}
                      </Badge>
                    </li>
                  ))}
                </ul>
                {!library.duplicates_folder && library.collisions.some((c) => c.same_content) && (
                  <p className="text-muted-foreground">
                    Sem a pasta de duplicatas, a mesma foto também fica na entrada.
                    <Button variant="link" nativeButton={false} render={<Link to="/config" />}>
                      Abrir a Configuração
                    </Button>
                  </p>
                )}
              </div>
            )}

            {/* Confirmação */}
            <div className="flex flex-wrap items-center gap-3">
              <Button
                disabled={preview.photos === 0 || apply.isPending}
                onClick={() => apply.mutate({ fingerprint: preview.fingerprint })}
              >
                {apply.isPending && <Spinner />}
                Aplicar {formatCount(preview.photos, 'foto', 'fotos')}
              </Button>
              {preview.photos === 0 && sidecars.approved + library.rejected === 0 && (
                <p className="text-muted-foreground">
                  Nenhuma foto decidida ainda.
                  <Button variant="link" nativeButton={false} render={<Link to="/review" />}>
                    Abrir a Revisão
                  </Button>
                </p>
              )}
              {preview.photos === 0 && sidecars.approved + library.rejected > 0 && (
                <p className="text-muted-foreground">
                  Nada a aplicar: as fotos decididas não têm para onde ir agora.
                </p>
              )}
            </div>
          </>
        )}
      </CardContent>
    </Card>
  )
}
