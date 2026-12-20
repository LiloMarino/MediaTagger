import { Badge } from '@/shared/components/ui/badge'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'
import { Skeleton } from '@/shared/components/ui/skeleton'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/shared/components/ui/table'
import { formatNumber, formatProportion } from '@/shared/lib/format'

import { useGroupingCutoffs } from './api'
import { MetricLabel } from './MetricLabel'

const CUTOFF = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 2 })

export function GroupingCutoffsCard() {
  const { data, error } = useGroupingCutoffs()

  return (
    <Card>
      <CardHeader>
        <CardTitle>Grupos pela imagem</CardTitle>
        <CardDescription>
          Compara os cortes que separam, dentro de um grupo por horário, as mídias que mostram cenas
          diferentes. Usa as mídias da última rodada e os vetores da Biblioteca.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {error && <p className="text-sm text-destructive">{error.message}</p>}
        {!data && !error && <Skeleton className="h-32 w-full" />}
        {data?.reason && <p className="text-sm text-muted-foreground">{data.reason}</p>}
        {data && !data.reason && (
          <div className="flex flex-col gap-3">
            <p className="text-sm text-muted-foreground">
              Rodada {data.run_id}: {formatProportion(data.with_vector, data.media)} mídias com
              vetor da Biblioteca. As sem vetor ficam no maior pedaço do grupo delas.
            </p>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>
                    <MetricLabel
                      label="Corte"
                      description="Até que distância duas imagens ainda contam como a mesma cena."
                      hint={
                        <>
                          <p>
                            A distância mede o quanto duas imagens diferem, de 0 (iguais) a 1 (nada
                            a ver). O corte é o limite: imagens mais próximas que ele ficam no mesmo
                            grupo.
                          </p>
                          <p>
                            Corte maior junta mais mídias em cada grupo; corte menor separa mais.
                            "Só horário" é o agrupamento sem olhar a imagem.
                          </p>
                        </>
                      }
                    />
                  </TableHead>
                  <TableHead>
                    <MetricLabel
                      label="Teto"
                      description="O melhor acerto possível com uma só tag por grupo."
                      hint={
                        <>
                          <p>
                            Quantas mídias receberiam a tag certa se cada grupo ganhasse a tag mais
                            comum entre as suas mídias. Quanto maior, melhor.
                          </p>
                          <p>
                            Exemplo: "90%" quer dizer que 9 de cada 10 mídias têm a tag da maioria
                            do próprio grupo; a décima ficou num grupo de outro assunto. Um corte
                            menor tende a subir o teto, mas gera mais grupos para o modelo
                            responder.
                          </p>
                        </>
                      }
                    />
                  </TableHead>
                  <TableHead className="text-right">Grupos</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.rows.map((row) => (
                  <TableRow key={row.cutoff ?? 'time'}>
                    <TableCell>
                      {row.cutoff === null ? 'Só horário' : CUTOFF.format(row.cutoff)}{' '}
                      {row.is_default && <Badge variant="secondary">Padrão</Badge>}
                    </TableCell>
                    <TableCell>{formatProportion(row.ceiling.hits, row.ceiling.total)}</TableCell>
                    <TableCell className="text-right">{formatNumber(row.groups)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </CardContent>
    </Card>
  )
}
