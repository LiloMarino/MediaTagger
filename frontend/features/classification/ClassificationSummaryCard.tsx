import type { ClassificationSummary } from '@/shared/api/classification'
import { CountRow } from '@/shared/components/CountRow'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'
import { formatCount, formatNumber } from '@/shared/lib/format'

type ClassificationSummaryCardProps = {
  summary: ClassificationSummary
}

// O que o modelo já respondeu sobre as mídias que o lote considera, em mídias e em grupos.
export function ClassificationSummaryCard({ summary }: ClassificationSummaryCardProps) {
  const { eligible } = summary

  return (
    <Card>
      <CardHeader>
        <CardTitle>
          Mídias para classificar: {formatNumber(eligible)} em{' '}
          {formatCount(summary.groups, 'grupo', 'grupos')}
        </CardTitle>
        <CardDescription>
          {formatCount(summary.waiting, 'mídia espera', 'mídias esperam')} resposta, em{' '}
          {formatCount(summary.groups_waiting, 'grupo', 'grupos')}. As mídias da entrada, lidas por
          inteiro e fora das duplicatas marcadas, são separadas em grupos pelo horário em que foram
          feitas; o modelo responde a um grupo de cada vez.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-2 text-sm">
        <CountRow
          label="Esperam resposta"
          count={summary.waiting}
          of={eligible}
          hint={
            <p>
              Mídias de grupos que o modelo ainda não respondeu, ou que mudaram depois da resposta.
              É a fila do próximo lote. Exemplo: 120 de 400 (30%) quer dizer que o lote ainda tem
              120 mídias a fazer.
            </p>
          }
        />
        <CountRow
          label="Com tag da lista"
          count={summary.suggestion}
          of={eligible}
          hint={
            <p>
              O modelo escolheu para o grupo uma tag que já existe na árvore do digiKam. Fica
              guardada para a revisão; nada é gravado na mídia.
            </p>
          }
        />
        <CountRow
          label="Com tag nova"
          count={summary.new_tag}
          of={eligible}
          hint={
            <p>
              O modelo achou que o grupo é um assunto que a árvore ainda não tem e propôs um nome
              dentro de um ramo existente. Na revisão, a pessoa confirma ou muda o nome antes de
              aprovar.
            </p>
          }
        />
        <CountRow
          label={'Respondidas "nenhuma destas"'}
          count={summary.none_of_these}
          of={eligible}
          hint={
            <>
              <p>O modelo disse que nenhuma tag da lista serve para o grupo.</p>
              <p>
                Um número alto pode indicar mídias de um assunto que a árvore não cobre ou um modelo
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
              A resposta veio fora do formato esperado, o servidor do modelo não respondeu ou uma
              mídia não abriu. A falha fica registrada com o motivo e o grupo vai para a revisão.
              Quanto mais perto de 0, melhor.
            </p>
          }
        />
      </CardContent>
    </Card>
  )
}
