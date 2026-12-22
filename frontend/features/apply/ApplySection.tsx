import { Link } from 'react-router'

import { inTagTree, useLibraryMode } from '@/shared/api/config'
import { BoxList } from '@/shared/components/BoxList'
import { CountRow } from '@/shared/components/CountRow'
import { SectionHeading } from '@/shared/components/SectionHeading'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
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
  const mode = useLibraryMode()

  const { sidecars, library } = preview ?? {}
  const toWrite = sidecars ? sidecars.to_create + sidecars.to_update : 0

  return (
    <Card>
      <CardHeader>
        <CardTitle>Aplicar a revisão</CardTitle>
        <CardDescription>
          {mode === 'digikam'
            ? 'Grava as tags aprovadas nos sidecars e leva cada foto aprovada para a pasta do ano na Biblioteca.'
            : 'Grava as tags aprovadas nos sidecars e leva cada foto aprovada para a pasta do ano na Biblioteca e, quando ela tem uma tag do ramo de eventos, para a pasta do evento dentro dele.'}{' '}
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
              <SectionHeading>Sidecars</SectionHeading>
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
                <SectionHeading
                  hint={
                    <p>
                      Cada linha é uma tag e quantas das fotos a gravar a recebem. Exemplo: 12 de 40
                      (30%) quer dizer que 12 das 40 fotos ganham essa tag. &quot;nova&quot; marca a
                      tag que ainda não existe {inTagTree(mode)}
                      {mode === 'digikam'
                        ? ': ela passa a existir quando o digiKam ler o sidecar.'
                        : '.'}
                    </p>
                  }
                >
                  Tags a gravar
                </SectionHeading>
                <BoxList scroll>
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
                </BoxList>
              </div>
            )}

            {/* Biblioteca */}
            <div className="flex flex-col gap-2">
              <SectionHeading>Biblioteca</SectionHeading>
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
              {library.folders.length > 0 && (
                <BoxList>
                  {library.folders.map((entry) => (
                    <li key={entry.folder} className="flex items-center justify-between gap-4">
                      <span className="break-all">{entry.folder}</span>
                      <span className="text-muted-foreground">
                        {formatProportion(entry.media_count, library.to_library)}
                      </span>
                    </li>
                  ))}
                </BoxList>
              )}
              {library.folders.length === 0 && library.years.length > 0 && (
                <BoxList>
                  {library.years.map((entry) => (
                    <li key={entry.year} className="flex items-center justify-between gap-4">
                      <span>{entry.year}</span>
                      <span className="text-muted-foreground">
                        {formatProportion(entry.media_count, library.to_library)}
                      </span>
                    </li>
                  ))}
                </BoxList>
              )}
              {library.without_date > 0 && (
                <p className="text-muted-foreground">
                  {formatCount(library.without_date, 'foto aprovada fica', 'fotos aprovadas ficam')}{' '}
                  na entrada: sem data para escolher a pasta do ano.
                </p>
              )}
            </div>

            {/* Nomes que já existem no destino */}
            {library.collisions.length > 0 && (
              <div className="flex flex-col gap-2">
                <SectionHeading
                  hint={
                    <p>
                      Nenhum arquivo é sobrescrito. Se o destino tem a mesma foto (mesmo conteúdo),
                      ela vai para a Lixeira; se tem outro arquivo com o mesmo nome, ela fica na
                      entrada. Exemplo: 3 de 40 (8%) quer dizer que 3 das 40 fotos batem num nome
                      que já existe.
                    </p>
                  }
                >
                  Nomes que já existem no destino
                </SectionHeading>
                <BoxList scroll>
                  {library.collisions.map((collision) => (
                    <li key={collision.path} className="flex items-center justify-between gap-4">
                      <span className="break-all">{collision.relative}</span>
                      <Badge variant={collision.same_content ? 'secondary' : 'warning'}>
                        {collision.same_content
                          ? 'mesma foto: vai para a Lixeira'
                          : 'outro arquivo: fica na entrada'}
                      </Badge>
                    </li>
                  ))}
                </BoxList>
              </div>
            )}
          </>
        )}
      </CardContent>
      {/* Confirmação */}
      {!busy && preview && sidecars && library && !isFetching && (
        <CardFooter className="flex flex-wrap items-center gap-3 text-sm">
          <Button
            disabled={preview.photos === 0 || apply.isPending}
            onClick={() => apply.mutate({ fingerprint: preview.fingerprint })}
          >
            {apply.isPending && <Spinner />}
            Aplicar {formatCount(preview.photos, 'foto', 'fotos')}
          </Button>
          {preview.photos === 0 && sidecars.approved === 0 && (
            <p className="text-muted-foreground">
              Nenhuma foto decidida ainda.
              <Button variant="link" nativeButton={false} render={<Link to="/review" />}>
                Abrir a Revisão
              </Button>
            </p>
          )}
          {preview.photos === 0 && sidecars.approved > 0 && (
            <p className="text-muted-foreground">
              Nada a aplicar: as fotos decididas não têm para onde ir agora.
            </p>
          )}
        </CardFooter>
      )}
    </Card>
  )
}
