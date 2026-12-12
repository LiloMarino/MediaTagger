import type { ClassificationSummary } from '@/shared/api/classification'
import { CountRow } from '@/shared/components/CountRow'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'
import { formatNumber } from '@/shared/lib/format'

type ClassificationSummaryCardProps = {
  summary: ClassificationSummary
}

// O que o modelo já respondeu sobre as fotos que o lote considera.
export function ClassificationSummaryCard({ summary }: ClassificationSummaryCardProps) {
  const { eligible } = summary

  return (
    <Card>
      <CardHeader>
        <CardTitle>Fotos para classificar: {formatNumber(eligible)}</CardTitle>
        <CardDescription>
          Fotos presentes na entrada, lidas por inteiro e fora das duplicatas marcadas.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-2 text-sm">
        <CountRow
          label="Esperam resposta"
          count={summary.waiting}
          of={eligible}
          hint={
            <p>
              Fotos que o modelo ainda não respondeu, ou cujo conteúdo mudou depois da resposta. É a
              fila do próximo lote. Exemplo: 120 de 400 (30%) quer dizer que o lote ainda tem 120
              fotos a fazer.
            </p>
          }
        />
        <CountRow
          label="Com sugestão"
          count={summary.suggestion}
          of={eligible}
          hint={
            <p>
              O modelo escolheu de 1 a 3 tags da árvore do digiKam para a foto. Fica guardada para a
              revisão; nada é gravado na foto.
            </p>
          }
        />
        <CountRow
          label={'Respondidas "nenhuma destas"'}
          count={summary.none_of_these}
          of={eligible}
          hint={
            <>
              <p>O modelo disse que nenhuma tag da lista serve para a foto.</p>
              <p>
                Um número alto pode indicar fotos de um assunto que a árvore não cobre ou um modelo
                cauteloso demais.
              </p>
            </>
          }
        />
        <CountRow
          label="Falharam"
          count={summary.failed}
          of={eligible}
          hint={
            <p>
              A resposta veio fora do formato esperado, o servidor do modelo não respondeu ou a foto
              não abriu. A falha fica registrada com o motivo e a foto vai para a revisão. Quanto
              mais perto de 0, melhor.
            </p>
          }
        />
      </CardContent>
    </Card>
  )
}
