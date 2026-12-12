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
import { formatNumber, formatPercent, formatProportion } from '@/shared/lib/format'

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

// Os quatro grupos do grupo principal, na ordem em que cada foto é conferida.
function GroupsSection({ runs }: ReportSectionsProps) {
  const groupRow = (
    key: 'wrong_tag' | 'none_of_these' | 'incomplete' | 'correct',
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
      title="Acerto nas fotos que já têm tag"
      description="Cada foto com tag cai em exatamente um grupo. Contam só as fotos com resposta válida do modelo."
      runs={runs}
    >
      {groupRow(
        'wrong_tag',
        'Com tag errada',
        'O modelo disse pelo menos uma tag que a foto não tem.',
        <>
          <p>
            É o erro mais perigoso: uma tag errada pode passar na revisão sem ninguém notar. A
            comparação é pela tag exata: "Evento" numa foto que tem "Evento/Natal" conta como
            errada.
          </p>
          <p>
            Exemplo: "12 de 200 (6%)" quer dizer que em 12 das 200 fotos contadas o modelo disse
            alguma tag que a foto não tem. Quanto menor, melhor.
          </p>
          <p>Este grupo é conferido primeiro: a foto com uma tag certa e uma errada cai aqui.</p>
        </>,
      )}
      {groupRow(
        'none_of_these',
        '"Nenhuma destas" indevida',
        'A foto tem tag e o modelo disse "nenhuma destas".',
        <>
          <p>
            O modelo desistiu numa foto que o acervo já rotulou. Muitos casos indicam um modelo
            cauteloso demais, ou uma lista de tags que o prompt não deixou clara.
          </p>
          <p>Exemplo: "9 de 200 (5%)". Quanto menor, melhor. Conferido depois de "tag errada".</p>
        </>,
      )}
      {groupRow(
        'incomplete',
        'Incompleta',
        'Tudo o que o modelo disse está certo, mas faltou alguma tag.',
        <>
          <p>
            O modelo não errou, só deixou tag de fora. Dá pouco trabalho na revisão: basta
            acrescentar.
          </p>
          <p>Exemplo: a foto tem "Evento/Natal" e "Comida", e o modelo disse só "Evento/Natal".</p>
        </>,
      )}
      {groupRow(
        'correct',
        'Certa',
        'O modelo disse exatamente as tags da foto.',
        <>
          <p>
            Das fotos que o acervo já rotulou, em quantas as tags do modelo bateram por inteiro com
            as suas. Exemplo: "160 de 200 (80%)" quer dizer que em 160 das 200 fotos contadas não
            sobra nada a corrigir.
          </p>
          <p>Quanto maior, melhor.</p>
        </>,
      )}
    </SectionCard>
  )
}

function PeopleOnlySection({ runs }: ReportSectionsProps) {
  return (
    <SectionCard
      title="Fotos que só têm tag de pessoa"
      description="Fotos sem tag fora de pessoa: o certo é o modelo não sugerir tag nenhuma."
      runs={runs}
    >
      <MetricRow
        runs={runs}
        label={'Disse "nenhuma destas"'}
        description={
          'Das fotos sem tag fora de pessoa, em quantas o modelo disse "nenhuma destas".'
        }
        hint={
          <>
            <p>
              O reconhecimento de pessoas é do digiKam, então estas fotos não têm tag para o modelo
              acertar: o esperado é "nenhuma destas".
            </p>
            <p>
              Exemplo: "7 de 10 (70%)" quer dizer que em 7 das 10 fotos o modelo se absteve. Quanto
              maior, melhor; as outras 3 receberam tags que ninguém pediu.
            </p>
          </>
        }
        cell={({ people_only }) => formatProportion(people_only.none_of_these, people_only.total)}
      />
      <MetricRow
        runs={runs}
        label="Tags que ele inventou"
        description="As tags que o modelo disse nessas fotos, e quantas vezes cada uma."
        hint={
          'Cada tag aqui apareceu numa foto que o acervo marcou só com pessoas. Ajuda a ver o que o modelo vê onde não devia, como "Festa" em toda foto com muita gente.'
        }
        cell={({ people_only }) =>
          people_only.invented.length === 0 ? (
            'nenhuma'
          ) : (
            <ul>
              {people_only.invented.map((invented) => (
                <li key={invented.tag}>
                  {invented.tag} ({formatNumber(invented.count)})
                </li>
              ))}
            </ul>
          )
        }
      />
    </SectionCard>
  )
}

function FailuresSection({ runs }: ReportSectionsProps) {
  return (
    <SectionCard
      title="Falhas e fotos fora das contas"
      description="Fica fora dos grupos e das contas por tag; aparece só aqui."
      runs={runs}
    >
      <MetricRow
        runs={runs}
        label="Falhas"
        description="Fotos em que não saiu uma resposta que sirva."
        hint={
          <>
            <p>
              O servidor não respondeu a tempo, caiu, ou respondeu algo fora do formato pedido. A
              foto fica sem resposta e vai para a revisão manual.
            </p>
            <p>Exemplo: "3 de 200 (2%)". Quanto menor, melhor; muitas falhas pedem outro modelo.</p>
          </>
        }
        cell={({ failures }) => formatProportion(failures.failed, failures.processed)}
      />
      <MetricRow
        runs={runs}
        label="Motivos das falhas"
        description="As falhas agrupadas pelo motivo."
        hint="O motivo que o servidor ou a leitura da resposta deu, com a contagem de fotos."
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
        label="Arquivos que sumiram"
        description="Fotos sorteadas cujo arquivo não está mais no disco."
        hint="Estas fotos nem foram enviadas ao modelo e não entram em conta nenhuma."
        cell={({ missing }) => `${formatNumber(missing)} ${missing === 1 ? 'foto' : 'fotos'}`}
      />
      <MetricRow
        runs={runs}
        label="Ainda por processar"
        description="Fotos sorteadas que a rodada ainda não classificou."
        hint="Numa rodada parada ou em andamento, o relatório mostra só o que já foi processado. Retome a rodada para completar."
        cell={({ pending }) => `${formatNumber(pending)} ${pending === 1 ? 'foto' : 'fotos'}`}
      />
    </SectionCard>
  )
}

function TimingSection({ runs }: ReportSectionsProps) {
  return (
    <SectionCard
      title="Tempo"
      description="Quanto o modelo leva por foto e quanto levaria na pasta de entrada de agora."
      runs={runs}
    >
      <MetricRow
        runs={runs}
        label="Tempo médio por foto"
        description="Média dos segundos de cada chamada em que o servidor respondeu."
        hint={
          <>
            <p>
              Soma dos segundos dividida pelo número de fotos em que o servidor respondeu; as
              chamadas sem resposta ficam fora da média.
            </p>
            <p>
              Exemplo: "9,8 s" quer dizer que cada foto leva cerca de 10 segundos. Quanto menor,
              mais rápido.
            </p>
          </>
        }
        cell={({ timing }) =>
          timing.mean_seconds === null
            ? 'sem chamadas com resposta'
            : `${formatSeconds(timing.mean_seconds)} (média de ${formatNumber(timing.answered)} ${timing.answered === 1 ? 'foto' : 'fotos'})`
        }
      />
      <MetricRow
        runs={runs}
        label="Projeção para a pasta de entrada"
        description="As fotos da pasta de entrada de agora vezes o tempo médio."
        hint={
          <>
            <p>
              Conta as fotos da pasta de entrada (subpastas incluídas, sem os vídeos) e multiplica
              pelo tempo médio por foto. É uma estimativa para decidir se o modelo cabe no seu
              tempo, por exemplo rodando de madrugada.
            </p>
            <p>Exemplo: "4.350 fotos × 9,8 s ≈ 11,8 horas".</p>
          </>
        }
        cell={({ timing }) => {
          if (timing.inbox_photos === null) return 'Configure a pasta de entrada.'
          if (timing.mean_seconds === null || timing.projected_hours === null) {
            return 'sem chamadas com resposta'
          }
          return formatProjection(timing.inbox_photos, timing.mean_seconds, timing.projected_hours)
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
          ? 'Nenhuma foto da amostra tem a tag.'
          : `Das ${formatNumber(stat.with_tag)} fotos que têm a tag, o modelo a disse em ${formatNumber(stat.hits)} (${formatPercent(stat.hits, stat.with_tag)}).`}
      </p>
      <p>
        {stat.said === 0
          ? 'O modelo não disse a tag.'
          : `Das ${formatNumber(stat.said)} vezes que o modelo a disse, ${formatNumber(stat.hits)} estavam certas (${formatPercent(stat.hits, stat.said)}).`}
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
      description="Como o modelo se sai em cada tag, nas fotos que já têm tag."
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
                Duas perguntas por tag. A primeira: das fotos que têm a tag, em quantas o modelo a
                disse (se ele deixa a tag passar). A segunda: das vezes que ele a disse, quantas
                estavam certas (se ele a põe onde não devia).
              </p>
              <p>
                Exemplo: "das 10 fotos que têm X, o modelo disse X em 9" e "das 12 vezes que disse
                X, 9 estavam certas". Quanto maiores as duas, melhor. Cuidado com tags de poucas
                fotos: "2 de 2" é um número pequeno demais para confiar.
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
      <GroupsSection runs={runs} />
      <PeopleOnlySection runs={runs} />
      <FailuresSection runs={runs} />
      <TimingSection runs={runs} />
      <TagsSection runs={runs} />
    </div>
  )
}
