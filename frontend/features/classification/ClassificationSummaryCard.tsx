import type { ClassificationSummary } from '@/shared/api/classification'
import { inTagTree, useLibraryMode } from '@/shared/api/config'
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

// A cascata sobre as mídias que o lote considera: o que as fotos parecidas resolveram, o que espera
// o modelo e o que o modelo já respondeu.
export function ClassificationSummaryCard({ summary }: ClassificationSummaryCardProps) {
  const mode = useLibraryMode()
  const { eligible } = summary

  return (
    <Card>
      <CardHeader>
        <CardTitle>
          Mídias para classificar: {formatNumber(eligible)} em{' '}
          {formatCount(summary.groups, 'grupo', 'grupos')}
        </CardTitle>
        <CardDescription>
          As mídias da entrada, lidas por inteiro e fora das duplicatas marcadas, são separadas em
          grupos pelo horário em que foram feitas e pela imagem. As fotos parecidas respondem
          primeiro; o modelo responde aos grupos que sobram, um de cada vez.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-2 text-sm">
        <CountRow
          label={`Resolvidas pelas fotos parecidas (${formatCount(summary.level_zero_groups, 'grupo', 'grupos')})`}
          count={summary.level_zero}
          of={eligible}
          hint={
            <p>
              Mídias de grupos em que as fotos parecidas da Biblioteca concordaram numa tag, sem o
              modelo de visão. Exemplo: 300 de 400 (75%) quer dizer que 300 mídias já têm a tag
              sugerida e só falta a revisão.
            </p>
          }
        />
        <CountRow
          label={`Esperam o modelo (${formatCount(summary.groups_waiting, 'grupo', 'grupos')})`}
          count={summary.waiting}
          of={eligible}
          hint={
            <p>
              Mídias de grupos que nenhum nível respondeu ainda, ou que mudaram depois da resposta.
              É a fila do modelo no próximo lote. Exemplo: 120 de 400 (30%) quer dizer que o modelo
              ainda tem 120 mídias a fazer.
            </p>
          }
        />
        <CountRow
          label={`Respondidas pelo modelo (${formatCount(summary.model_answered_groups, 'grupo', 'grupos')})`}
          count={summary.model_answered}
          of={eligible}
          hint={
            <p>
              Mídias de grupos que o modelo de visão respondeu, com tag, com tag nova, sem tag que
              sirva ou com falha. As linhas abaixo dividem este número.
            </p>
          }
        />
        <CountRow
          label={`Respondidas pelo modelo maior (${formatCount(summary.heavy_answered_groups, 'grupo', 'grupos')})`}
          count={summary.heavy_answered}
          of={summary.model_answered}
          hint={
            <p>
              Parte das respondidas pelo modelo: mídias de grupos que o modelo principal deixou sem
              resolução (confiança baixa ou "nenhuma destas") e que o modelo maior respondeu de
              novo. Exemplo: 20 de 300 (7%) quer dizer que 20 mídias tiveram a resposta refeita pelo
              modelo maior.
            </p>
          }
        />
        <CountRow
          label="Com tag da lista"
          count={summary.suggestion}
          of={summary.model_answered}
          hint={
            <p>
              O modelo escolheu para o grupo uma tag que já existe {inTagTree(mode)}. Fica guardada
              para a revisão; nada é gravado na mídia.
            </p>
          }
        />
        <CountRow
          label="Com tag nova"
          count={summary.new_tag}
          of={summary.model_answered}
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
          of={summary.model_answered}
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
          of={summary.model_answered}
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
