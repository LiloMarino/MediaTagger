import { Link } from 'react-router'

import { isSidecarsPreviewChanged, useSidecarsPreview, useWriteSidecars } from '@/api/apply'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { Spinner } from '@/components/ui/spinner'
import { CountRow } from '@/pages/CountRow'
import { formatCount, formatProportion } from '@/pages/format'
import { InfoHint } from '@/pages/InfoHint'

type SidecarsSectionProps = {
  // Há um trabalho rodando: a prévia espera ele terminar.
  busy: boolean
}

export function SidecarsSection({ busy }: SidecarsSectionProps) {
  const { data: preview, error, isFetching } = useSidecarsPreview(!busy)
  const write = useWriteSidecars()
  const toWrite = preview ? preview.to_create + preview.to_update : 0

  return (
    <Card>
      <CardHeader>
        <CardTitle>Gravar as tags nos sidecars</CardTitle>
        <CardDescription>
          Cada foto aprovada com tag ganha um arquivo .xmp ao lado dela com as tags da revisão. A
          foto não é tocada, e um sidecar que já existe só recebe as tags que faltam.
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
        {write.error && (
          <Alert variant={isSidecarsPreviewChanged(write.error) ? 'default' : 'destructive'}>
            <AlertTitle>
              {isSidecarsPreviewChanged(write.error)
                ? 'A prévia mudou'
                : 'Não foi possível gravar'}
            </AlertTitle>
            <AlertDescription>
              {write.error.message}
              {isSidecarsPreviewChanged(write.error) &&
                ' A prévia abaixo já é a nova: confira e confirme de novo.'}
            </AlertDescription>
          </Alert>
        )}
        {write.isSuccess && !busy && (
          <Alert>
            <AlertTitle>Gravação concluída</AlertTitle>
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
        {!busy && preview && !isFetching && (
          <>
            {/* Contagens */}
            <div className="flex flex-col gap-2">
              <CountRow
                label="Sidecars novos"
                count={preview.to_create}
                of={preview.approved}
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
                count={preview.to_update}
                of={preview.approved}
                hint={
                  <p>
                    Fotos cujo sidecar já existe mas ainda não tem todas as tags aprovadas. Só as
                    tags que faltam entram; o resto do sidecar fica como estava, e uma cópia dele
                    é guardada antes.
                  </p>
                }
              />
              <CountRow
                label="Já com todas as tags"
                count={preview.already_complete}
                of={preview.approved}
                hint={
                  <p>
                    Fotos cujo sidecar já tem todas as tags aprovadas. Elas são puladas, e gravar
                    de novo não muda nada.
                  </p>
                }
              />
              <CountRow
                label="Aprovadas sem tag"
                count={preview.without_tags}
                of={preview.approved}
                hint={
                  <p>
                    Fotos aprovadas sem nenhuma tag (o modelo não achou uma e ninguém escolheu).
                    Elas não ganham sidecar.
                  </p>
                }
              />
            </div>

            {/* Tags */}
            {preview.tags.length > 0 && (
              <div className="flex flex-col gap-2">
                <p className="flex items-center gap-1.5 font-medium">
                  Tags a gravar
                  <InfoHint>
                    <p>
                      Cada linha é uma tag e quantas das fotos a gravar a recebem. Exemplo: 12 de
                      40 (30%) quer dizer que 12 das 40 fotos ganham essa tag. &quot;nova&quot;
                      marca a tag que ainda não existe na árvore do digiKam: ela passa a existir
                      quando o digiKam ler o sidecar.
                    </p>
                  </InfoHint>
                </p>
                <ul className="flex max-h-64 flex-col gap-1 overflow-y-auto rounded-lg border p-2">
                  {preview.tags.map((entry) => (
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

            {/* Confirmação */}
            <div className="flex flex-wrap items-center gap-3">
              <Button
                disabled={toWrite === 0 || write.isPending}
                onClick={() => write.mutate({ fingerprint: preview.fingerprint })}
              >
                {write.isPending && <Spinner />}
                Gravar {formatCount(toWrite, 'sidecar', 'sidecars')}
              </Button>
              {toWrite === 0 && preview.approved === 0 && (
                <p className="text-muted-foreground">
                  Nenhuma foto aprovada ainda.
                  <Button variant="link" nativeButton={false} render={<Link to="/review" />}>
                    Abrir a Revisão
                  </Button>
                </p>
              )}
              {toWrite === 0 && preview.approved > 0 && (
                <p className="text-muted-foreground">
                  Nada a gravar: as fotos aprovadas já têm as tags nos sidecars ou estão sem tag.
                </p>
              )}
            </div>
          </>
        )}
      </CardContent>
    </Card>
  )
}
