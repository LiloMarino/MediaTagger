import type { ReactNode } from 'react'

import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/shared/components/ui/table'
import { formatCount, formatNumber, formatPercent, formatProportion } from '@/shared/lib/format'

import type { RunReport } from './api'
import { formatProjection, formatSeconds } from './format'
import { MetricLabel } from './MetricLabel'

type Report = RunReport['report']
type TagStat = Report['tags'][number]

type ReportSectionsProps = {
  // Uma rodada mostra o relatório; duas mostram a comparação, uma coluna para cada.
  runs: RunReport[]
}

type SectionCardProps = {
  title: string
  description: string
  runs: RunReport[]
  children: ReactNode
}

function SectionCard({ title, description, runs, children }: SectionCardProps) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      <CardContent>
        <Table>
          {runs.length > 1 && (
            <TableHeader>
              <TableRow>
                <TableHead />
                {runs.map(({ run }) => (
                  <TableHead key={run.id} className="whitespace-normal">
                    Rodada {run.id} · {run.model}
                  </TableHead>
                ))}
              </TableRow>
            </TableHeader>
          )}
          <TableBody>{children}</TableBody>
        </Table>
      </CardContent>
    </Card>
  )
}

type MetricRowProps = {
  runs: RunReport[]
  label: ReactNode
  description: string
  hint: ReactNode
  cell: (report: Report) => ReactNode
}

function MetricRow({ runs, label, description, hint, cell }: MetricRowProps) {
  return (
    <TableRow>
      <TableCell className="w-2/5 align-top whitespace-normal">
        <MetricLabel label={label} description={description} hint={hint} />
      </TableCell>
      {runs.map(({ run, report }) => (
        <TableCell key={run.id} className="align-top whitespace-normal">
          {cell(report)}
        </TableCell>
      ))}
    </TableRow>
  )
}

function AccuracySection({ runs }: ReportSectionsProps) {
  return (
    <SectionCard
      title="Acerto nas mídias que já têm tag"
      description="Para cada mídia, a tag que o app daria (a do grupo, ou a própria da mídia quando ela destoa do grupo) é comparada com as tags que ela já tem no acervo. Contam só os grupos com resposta válida."
      runs={runs}
    >
      <MetricRow
        runs={runs}
        label="Acerto"
        description="Das mídias, em quantas a tag dada está entre as que o acervo já tem."
        hint={
          <>
            <p>
              A cada 100 mídias, quantas receberiam a tag certa. Exemplo: "164 de 200 (82%)" quer
              dizer que 164 das 200 mídias contadas ficariam com uma tag que o acervo confirma.
            </p>
            <p>
              Quanto maior, melhor; o que importa é o quão perto ele chega do teto do agrupamento,
              logo abaixo. "Tag nova" e "nenhuma destas" não dão tag, então contam como não
              acertadas.
            </p>
          </>
        }
        cell={({ accuracy }) =>
          accuracy.total === 0
            ? 'sem resposta contada'
            : `${formatPercent(accuracy.hits, accuracy.total)} (${formatNumber(accuracy.hits)} de ${formatNumber(accuracy.total)} mídias)`
        }
      />
      <MetricRow
        runs={runs}
        label="Teto do agrupamento"
        description="O melhor acerto possível dando uma só tag por grupo."
        hint={
          <>
            <p>
              O acerto que se teria se o modelo sempre escolhesse a tag mais comum entre as mídias
              de cada grupo. Como o grupo inteiro recebe uma tag, mídias de assuntos diferentes no
              mesmo grupo não podem ser todas certas, por melhor que o modelo seja.
            </p>
            <p>
              Exemplo: "186 de 200 (93%)" quer dizer que, mesmo com um modelo perfeito, 14 mídias
              ficariam sem a tag certa por terem caído num grupo de outro assunto. O teto mostra
              quanto o agrupamento por horário limita o resultado; o acerto não passa dele.
            </p>
          </>
        }
        cell={({ ceiling }) =>
          ceiling.total === 0
            ? 'sem resposta contada'
            : `${formatPercent(ceiling.hits, ceiling.total)} (${formatNumber(ceiling.hits)} de ${formatNumber(ceiling.total)} mídias)`
        }
      />
    </SectionCard>
  )
}

function GroupsSection({ runs }: ReportSectionsProps) {
  const outcomeRow = (
    key: 'tag' | 'new_tag' | 'none_of_these',
    label: string,
    description: string,
    hint: ReactNode,
  ) => (
    <MetricRow
      runs={runs}
      label={label}
      description={description}
      hint={hint}
      cell={({ groups }) => formatProportion(groups[key], groups.total)}
    />
  )

  return (
    <SectionCard
      title="Como o modelo respondeu os grupos"
      description="As mídias foram separadas em grupos pelo horário; cada grupo teve uma resposta. Contam só os grupos com resposta válida."
      runs={runs}
    >
      {outcomeRow(
        'tag',
        'Com tag da lista',
        'O modelo escolheu uma tag que já existe na árvore.',
        <p>
          Exemplo: "80 de 100 (80%)" quer dizer que em 80 dos 100 grupos o modelo deu uma tag da
          árvore do digiKam.
        </p>,
      )}
      {outcomeRow(
        'new_tag',
        'Com tag nova',
        'O modelo propôs uma tag que a árvore não tem.',
        <p>
          Na medição não há como conferir uma tag que não existe, então esses grupos não contam como
          acerto. Número alto pode indicar que a lista de tags não cobre o seu acervo, ou um modelo
          que inventa tag demais.
        </p>,
      )}
      {outcomeRow(
        'none_of_these',
        '"Nenhuma destas"',
        'O modelo disse que nenhuma tag serve para o grupo.',
        <p>
          Também não conta como acerto. Muitos casos indicam um modelo cauteloso demais ou grupos de
          assuntos que a árvore não cobre. Quanto menor, melhor.
        </p>,
      )}
      <MetricRow
        runs={runs}
        label="Chamadas ao modelo"
        description="Quantas vezes o app falou com o modelo nos grupos processados."
        hint={
          <p>
            Cada chamada manda ao modelo um mosaico de mídias numeradas. Mosaico de 4 mídias dá mais
            detalhe a cada mídia e gasta mais chamadas; o de 9 gasta menos. Quanto menos chamadas
            para o mesmo acerto, mais rápido o lote.
          </p>
        }
        cell={({ calls }) => formatNumber(calls)}
      />
    </SectionCard>
  )
}

function FailuresSection({ runs }: ReportSectionsProps) {
  return (
    <SectionCard
      title="Falhas e grupos fora das contas"
      description="Ficam fora do acerto e das contas por tag; aparecem só aqui."
      runs={runs}
    >
      <MetricRow
        runs={runs}
        label="Falhas"
        description="Grupos em que não saiu uma resposta que sirva."
        hint={
          <>
            <p>
              O servidor não respondeu a tempo, caiu, ou respondeu algo fora do formato pedido. O
              grupo fica sem resposta e vai para a revisão manual.
            </p>
            <p>Exemplo: "3 de 200 (2%)". Quanto menor, melhor; muitas falhas pedem outro modelo.</p>
          </>
        }
        cell={({ failures }) => `${formatProportion(failures.failed, failures.processed)} grupos`}
      />
      <MetricRow
        runs={runs}
        label="Motivos das falhas"
        description="As falhas agrupadas pelo motivo."
        hint="O motivo que o servidor ou a leitura da resposta deu, com a contagem de grupos."
        cell={({ failures }) =>
          failures.reasons.length === 0 ? (
            'nenhuma'
          ) : (
            <ul>
              {failures.reasons.map((reason) => (
                <li key={reason.reason}>
                  {reason.reason} ({formatNumber(reason.count)})
                </li>
              ))}
            </ul>
          )
        }
      />
      <MetricRow
        runs={runs}
        label="Ainda por processar"
        description="Grupos sorteados que a rodada ainda não classificou."
        hint="Numa rodada parada ou em andamento, o relatório mostra só o que já foi processado. Retome a rodada para completar."
        cell={({ pending }) => formatCount(pending, 'grupo', 'grupos')}
      />
    </SectionCard>
  )
}

function TimingSection({ runs }: ReportSectionsProps) {
  return (
    <SectionCard
      title="Tempo"
      description="Quanto o modelo leva por mídia e quanto levaria na pasta de entrada de agora."
      runs={runs}
    >
      <MetricRow
        runs={runs}
        label="Tempo médio por mídia"
        description="Segundos de cada chamada em que o servidor respondeu, divididos pelas mídias dos grupos."
        hint={
          <>
            <p>
              Soma dos segundos dos grupos em que o servidor respondeu dividida pelo número de
              mídias deles; as chamadas sem resposta ficam fora da média.
            </p>
            <p>
              Exemplo: "2,4 s" quer dizer que cada mídia leva cerca de 2 segundos, já dividido o
              tempo do grupo entre as mídias. Quanto menor, mais rápido.
            </p>
          </>
        }
        cell={({ timing }) =>
          timing.seconds_per_media === null
            ? 'sem chamadas com resposta'
            : `${formatSeconds(timing.seconds_per_media)} (média de ${formatCount(timing.media, 'mídia', 'mídias')} em ${formatCount(timing.answered_groups, 'grupo', 'grupos')})`
        }
      />
      <MetricRow
        runs={runs}
        label="Projeção para a pasta de entrada"
        description="As fotos da pasta de entrada de agora vezes o tempo médio por mídia."
        hint={
          <>
            <p>
              Conta as fotos da pasta de entrada (subpastas incluídas, sem os vídeos) e multiplica
              pelo tempo médio por mídia. É uma estimativa para decidir se o modelo cabe no seu
              tempo, por exemplo rodando de madrugada.
            </p>
            <p>Exemplo: "4.350 fotos × 2,4 s ≈ 2,9 horas".</p>
          </>
        }
        cell={({ timing }) => {
          if (timing.inbox_photos === null) return 'Configure a pasta de entrada.'
          if (timing.seconds_per_media === null || timing.projected_hours === null) {
            return 'sem chamadas com resposta'
          }
          return formatProjection(
            timing.inbox_photos,
            timing.seconds_per_media,
            timing.projected_hours,
          )
        }}
      />
    </SectionCard>
  )
}

function TagCell({ stat }: { stat: TagStat | undefined }) {
  if (!stat) return '—'
  return (
    <div className="flex flex-col gap-1">
      <p>
        {stat.with_tag === 0
          ? 'Nenhuma mídia da amostra tem a tag.'
          : `Das ${formatNumber(stat.with_tag)} mídias que têm a tag, ${formatNumber(stat.hits)} a receberiam (${formatPercent(stat.hits, stat.with_tag)}).`}
      </p>
      <p>
        {stat.given === 0
          ? 'O app não deu a tag a nenhuma mídia.'
          : `Das ${formatNumber(stat.given)} mídias a que o app deu a tag, ${formatNumber(stat.hits)} estavam certas (${formatPercent(stat.hits, stat.given)}).`}
      </p>
    </div>
  )
}

function TagsSection({ runs }: ReportSectionsProps) {
  const tags = [
    ...new Set(runs.flatMap(({ report }) => report.tags.map((stat) => stat.tag))),
  ].sort()

  return (
    <SectionCard
      title="Por tag"
      description="Como o app se sai em cada tag, nas mídias que já têm tag."
      runs={runs}
    >
      {tags.map((tag) => (
        <MetricRow
          key={tag}
          runs={runs}
          label={tag}
          description="Acerto desta tag."
          hint={
            <>
              <p>
                Duas perguntas por tag. A primeira: das mídias que têm a tag, em quantas o app a
                daria (se deixa a tag passar). A segunda: das vezes que o app deu a tag, quantas
                estavam certas (se a põe onde não devia).
              </p>
              <p>
                Exemplo: "das 10 mídias que têm X, 9 a receberiam" e "das 12 mídias a que o app deu
                X, 9 estavam certas". Quanto maiores as duas, melhor. Cuidado com tags de poucas
                mídias: "2 de 2" é um número pequeno demais para confiar.
              </p>
            </>
          }
          cell={({ tags: stats }) => <TagCell stat={stats.find((stat) => stat.tag === tag)} />}
        />
      ))}
      {tags.length === 0 && (
        <TableRow>
          <TableCell className="text-muted-foreground">Ainda não há resposta contada.</TableCell>
        </TableRow>
      )}
    </SectionCard>
  )
}

export function ReportSections({ runs }: ReportSectionsProps) {
  return (
    <div className="flex flex-col gap-4">
      <AccuracySection runs={runs} />
      <GroupsSection runs={runs} />
      <FailuresSection runs={runs} />
      <TimingSection runs={runs} />
      <TagsSection runs={runs} />
    </div>
  )
}
