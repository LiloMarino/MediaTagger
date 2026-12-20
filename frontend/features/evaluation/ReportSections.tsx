import type { ReactNode } from 'react'

import { Badge } from '@/shared/components/ui/badge'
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
import { formatProjection, formatSeconds, formatSimilarity } from './format'
import { MetricLabel } from './MetricLabel'

type Report = RunReport['report']
type TagStat = Report['tags'][number]

const CUTOFF = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 2 })

const NO_UNSEEN_GROUPS = 'nenhum grupo da amostra simulou evento inédito'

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
  cell: (report: Report, run: RunReport['run']) => ReactNode
}

function MetricRow({ runs, label, description, hint, cell }: MetricRowProps) {
  return (
    <TableRow>
      <TableCell className="w-2/5 align-top whitespace-normal">
        <MetricLabel label={label} description={description} hint={hint} />
      </TableCell>
      {runs.map(({ run, report }) => (
        <TableCell key={run.id} className="align-top whitespace-normal">
          {cell(report, run)}
        </TableCell>
      ))}
    </TableRow>
  )
}

type Rate = Report['ceiling']

// "164 de 200 (82%)" com a unidade da amostra; sem amostra, o aviso.
function rateText(rate: Rate, unit: string) {
  if (rate.total === 0) return 'sem resposta contada'
  return `${formatProportion(rate.hits, rate.total)} ${unit}`
}

function AccuracySection({ runs }: ReportSectionsProps) {
  return (
    <SectionCard
      title="Acerto por nível nas mídias que já têm tag"
      description="Para cada mídia, a tag que o app daria (a do grupo, ou a própria da mídia quando ela destoa do grupo) é comparada com as tags que ela já tem no acervo, em três níveis de rigor. Contam só os grupos com resposta válida e com a lista de tags inteira; os grupos de evento inédito simulado aparecem na seção própria."
      runs={runs}
    >
      <MetricRow
        runs={runs}
        label="Acerto exato"
        description="Das mídias, em quantas a tag dada é uma das que o acervo já tem."
        hint={
          <>
            <p>
              A cada 100 mídias, quantas receberiam exatamente a tag certa. Exemplo: "164 de 200
              mídias (82%)" quer dizer que 164 das 200 mídias contadas ficariam com uma tag que o
              acervo confirma.
            </p>
            <p>
              Quanto maior, melhor; o que importa é o quão perto ele chega do teto do agrupamento,
              logo abaixo. "Tag nova" e "nenhuma destas" não dão tag, então contam como não
              acertadas.
            </p>
          </>
        }
        cell={({ levels }) => rateText(levels.exact, 'mídias')}
      />
      <MetricRow
        runs={runs}
        label="Acerto no tipo"
        description="Como o exato, e também vale a tag-pai ou uma filha da tag certa."
        hint={
          <>
            <p>
              Conta como acerto a tag certa, a tag-pai dela ou uma filha dela. Exemplo: a mídia tem
              "Evento/Natal"; o app dar "Evento/Natal" (exato), "Evento" (pai) ou
              "Evento/Natal/Ceia" (filha) vale aqui; "Evento/Páscoa" não.
            </p>
            <p>
              Sempre é igual ou maior que o exato. A distância entre os dois mostra quantos erros
              foram "quase": o tipo certo com a tag mais ou menos específica do que a do acervo.
            </p>
          </>
        }
        cell={({ levels }) => rateText(levels.type, 'mídias')}
      />
      <MetricRow
        runs={runs}
        label="Acerto no ramo"
        description="Como o tipo, e também vale qualquer tag sob o mesmo primeiro nível da árvore."
        hint={
          <>
            <p>
              Conta como acerto quando a tag dada está sob o mesmo primeiro nível (o ramo) de uma
              das tags da mídia. Exemplo: a mídia tem "Evento/Natal"; o app dar "Evento/Páscoa"
              acerta o ramo "Evento" e erra o evento.
            </p>
            <p>
              Sempre é igual ou maior que o tipo. Se o ramo é alto e o exato é baixo, o modelo
              entende o tipo de assunto e erra qual é o evento.
            </p>
          </>
        }
        cell={({ levels }) => rateText(levels.branch, 'mídias')}
      />
      <MetricRow
        runs={runs}
        label="Teto do agrupamento"
        description="O melhor acerto exato possível dando uma só tag por grupo."
        hint={
          <>
            <p>
              O acerto que se teria se o modelo sempre escolhesse a tag mais comum entre as mídias
              de cada grupo. Como o grupo inteiro recebe uma tag, mídias de assuntos diferentes no
              mesmo grupo não podem ser todas certas, por melhor que o modelo seja.
            </p>
            <p>
              Exemplo: "186 de 200 mídias (93%)" quer dizer que, mesmo com um modelo perfeito, 14
              mídias ficariam sem a tag certa por terem caído num grupo de outro assunto. O teto
              mostra quanto o agrupamento por horário limita o resultado; o acerto exato não passa
              dele.
            </p>
          </>
        }
        cell={({ ceiling }) => rateText(ceiling, 'mídias')}
      />
    </SectionCard>
  )
}

type Simulation = NonNullable<Report['simulation']>
type LevelName = keyof Report['levels']

const SIMULATION_HINT = (
  <>
    <p>
      A simulação aprova a primeira metade dos grupos (em ordem de tempo) com as tags verdadeiras,
      como se você os tivesse revisado, e mede a outra metade duas vezes na mesma rodada. Na passada
      "sem aprovações", o índice de fotos parecidas e o calendário não têm nenhuma foto da amostra.
      Na passada "com aprovações", eles ganham só a metade aprovada, com as tags verdadeiras dela.
    </p>
    <p>
      A diferença entre as duas é o ganho de ter revisado a primeira metade. Ela é dada em pontos:
      de 50% para 60% são 10 pontos. Positiva quer dizer que a revisão ajudou; perto de 0, que não
      fez diferença.
    </p>
    <p>
      Em cada grupo medido, uma foto aprovada a até 2 dias dele não entra no voto, porque ficaria
      colada ao próprio evento. Só entram na comparação os grupos que já têm as duas respostas.
    </p>
  </>
)

// "+10 pontos" ou "−5 pontos": a diferença entre dois percentuais da mesma amostra.
function gainText(without: Rate, withApprovals: Rate) {
  if (without.total === 0 || withApprovals.total === 0) return 'sem comparação'
  const points = Math.round(
    (withApprovals.hits / withApprovals.total - without.hits / without.total) * 100,
  )
  if (points === 0) return 'sem diferença'
  return `${points > 0 ? '+' : '−'}${Math.abs(points)} pontos`
}

type SimulationCellProps = {
  level: LevelName
  simulation: Simulation | null | undefined
}

function SimulationCell({ level, simulation }: SimulationCellProps) {
  if (!simulation) return 'sem simulação'
  const without = simulation.without_approvals[level]
  const withApprovals = simulation.with_approvals[level]
  return (
    <div className="flex flex-col gap-0.5">
      <span>Sem aprovações: {rateText(without, 'mídias')}</span>
      <span>Com aprovações: {rateText(withApprovals, 'mídias')}</span>
      <span className="text-xs text-muted-foreground">
        Ganho da revisão: {gainText(without, withApprovals)}
      </span>
    </div>
  )
}

function SimulationSection({ runs }: ReportSectionsProps) {
  if (!runs.some(({ report }) => report.simulation)) return null
  return (
    <SectionCard
      title="Simulação de aprovações"
      description="A metade dos grupos que a simulação não aprovou, medida sem e com a outra metade aprovada no índice e no calendário. O ganho é o quanto revisar a primeira metade ajuda a acertar a segunda."
      runs={runs}
    >
      <MetricRow
        runs={runs}
        label="Grupos aprovados"
        description="Quantos grupos entraram como aprovados e quantos foram medidos."
        hint={SIMULATION_HINT}
        cell={({ simulation }) =>
          simulation
            ? `${formatCount(simulation.approved_groups, 'grupo aprovado', 'grupos aprovados')} (${formatCount(simulation.approved_media, 'mídia', 'mídias')}) · ${formatProportion(simulation.compared_groups, simulation.measured_groups)} grupos medidos com as duas respostas`
            : 'sem simulação'
        }
      />
      <MetricRow
        runs={runs}
        label="Acerto exato (metade medida)"
        description="Das mídias da metade não aprovada, em quantas a tag dada é uma das que o acervo já tem."
        hint={
          <>
            <p>
              Mesmo cálculo do acerto exato, só nos grupos medidos da simulação. Exemplo: "sem
              aprovações: 30 de 50 mídias (60%)" e "com aprovações: 35 de 50 (70%)" querem dizer que
              revisar a primeira metade fez 5 mídias a mais ficarem com a tag certa, um ganho de 10
              pontos.
            </p>
            <p>
              Quanto maior o ganho, mais vale revisar. Um ganho perto de 0 diz que as fotos
              aprovadas não ajudam a segunda metade, por exemplo porque os eventos dela são outros.
            </p>
          </>
        }
        cell={({ simulation }) => <SimulationCell level="exact" simulation={simulation} />}
      />
      <MetricRow
        runs={runs}
        label="Acerto no tipo (metade medida)"
        description="Como o exato, e também vale a tag-pai ou uma filha da tag certa."
        hint={<p>O mesmo critério do acerto no tipo, só nos grupos medidos da simulação.</p>}
        cell={({ simulation }) => <SimulationCell level="type" simulation={simulation} />}
      />
      <MetricRow
        runs={runs}
        label="Acerto no ramo (metade medida)"
        description="Como o tipo, e também vale qualquer tag sob o mesmo primeiro nível da árvore."
        hint={<p>O mesmo critério do acerto no ramo, só nos grupos medidos da simulação.</p>}
        cell={({ simulation }) => <SimulationCell level="branch" simulation={simulation} />}
      />
    </SectionCard>
  )
}

function UnseenSection({ runs }: ReportSectionsProps) {
  return (
    <SectionCard
      title="Evento inédito simulado"
      description="Grupos cuja tag mais comum só existe no acervo a até 2 dias do próprio grupo. Nesses grupos a tag sai da lista de tags e do calendário, para ver se o modelo propõe uma tag nova no lugar certo."
      runs={runs}
    >
      <MetricRow
        runs={runs}
        label="Grupos simulados"
        description="Quantos grupos da amostra tiveram a tag escondida."
        hint={
          <>
            <p>
              É o tamanho da amostra desta seção. Exemplo: "12 de 200 (6%)" quer dizer que em 12 dos
              200 grupos o evento é novo para o acervo e o modelo não pôde escolher a tag dele.
            </p>
            <p>
              Com menos de uns 10 grupos, as porcentagens abaixo balançam muito: "1 de 1 (100%)" não
              diz o mesmo que "80 de 80".
            </p>
          </>
        }
        cell={({ unseen, groups }) =>
          `${formatProportion(unseen.groups, groups.total)} grupos (${formatCount(unseen.media, 'mídia', 'mídias')})`
        }
      />
      <MetricRow
        runs={runs}
        label="Como o modelo respondeu"
        description="Dos grupos simulados, quantos receberam tag nova, tag da lista ou nenhuma destas."
        hint={
          <p>
            Com a tag certa fora da lista, o esperado é "tag nova". Tag da lista quer dizer que o
            modelo encaixou o evento em outra tag que já existe; "nenhuma destas" quer dizer que ele
            desistiu. Exemplo: "tag nova em 9 de 12" é bom; "tag da lista em 9 de 12" é o modelo
            forçando o evento numa tag errada.
          </p>
        }
        cell={({ unseen }) =>
          unseen.groups === 0 ? (
            NO_UNSEEN_GROUPS
          ) : (
            <ul>
              <li>Tag nova: {formatProportion(unseen.new_tag, unseen.groups)}</li>
              <li>Tag da lista: {formatProportion(unseen.existing_tag, unseen.groups)}</li>
              <li>Nenhuma destas: {formatProportion(unseen.none_of_these, unseen.groups)}</li>
            </ul>
          )
        }
      />
      <MetricRow
        runs={runs}
        label="Tag nova no ramo certo"
        description="O modelo propôs uma tag nova sob o mesmo primeiro nível da tag escondida."
        hint={
          <>
            <p>
              Exemplo: a tag escondida é "Evento/Aniversário/Maria" e o modelo propôs uma tag nova
              no ramo "Evento" ou "Evento/Aniversário": acertou o ramo. "7 de 12 (58%)" quer dizer
              que em 7 dos 12 grupos o modelo soube onde a tag nova mora.
            </p>
            <p>Quanto maior, melhor.</p>
          </>
        }
        cell={({ unseen }) =>
          unseen.branch.total === 0
            ? NO_UNSEEN_GROUPS
            : `${formatProportion(unseen.branch.hits, unseen.branch.total)} grupos`
        }
      />
      <MetricRow
        runs={runs}
        label="Tag nova no tipo certo"
        description="O modelo propôs a tag nova dentro da tag-pai da tag escondida."
        hint={
          <>
            <p>
              Exemplo: a tag escondida é "Evento/Aniversário/Maria" e o modelo propôs a tag nova
              dentro de "Evento/Aniversário", que é o pai dela: acertou o tipo. Só entram aqui os
              grupos cuja tag escondida tem a tag-pai entre os ramos que o modelo podia escolher.
            </p>
            <p>É mais exigente que o ramo. Quanto maior, melhor.</p>
          </>
        }
        cell={({ unseen }) =>
          unseen.type.total === 0
            ? 'nenhum grupo com a tag-pai entre os ramos'
            : `${formatProportion(unseen.type.hits, unseen.type.total)} grupos`
        }
      />
    </SectionCard>
  )
}

function NameQualitySection({ runs }: ReportSectionsProps) {
  return (
    <SectionCard
      title="Qualidade do nome novo"
      description="Quanto o nome que o modelo deu à tag nova se parece com o nome que quem usa deu à tag escondida."
      runs={runs}
    >
      <MetricRow
        runs={runs}
        label="Parecença do nome"
        description="De 0 (nada a ver) a 1 (mesmo sentido), a média dos nomes propostos nos grupos simulados."
        hint={
          <>
            <p>
              O app transforma cada nome em uma lista de números (o embedding, que guarda o sentido
              do texto) e mede o ângulo entre as duas listas (o cosseno). Exemplo: "Festa de Maria"
              contra "Aniversário" dá cerca de 0,7; "Festa de Maria" contra "Natal" dá bem menos.
            </p>
            <p>
              Quanto mais perto de 1, melhor. Como regra aproximada, acima de 0,7 costuma ser o
              mesmo assunto e abaixo de 0,4 é pouco relacionado, mas a escala muda com o modelo de
              embedding: use para comparar rodadas feitas com o mesmo modelo. Amostra pequena
              engana: "0,90 em 2 nomes" pesa pouco.
            </p>
          </>
        }
        cell={({ name_quality: quality }) => {
          if (quality.proposed === 0) return 'nenhum nome novo proposto em grupo inédito'
          const measured =
            quality.mean_similarity === null
              ? 'não medido'
              : `${formatSimilarity(quality.mean_similarity)} (média de ${formatCount(quality.measured, 'nome', 'nomes')} de ${formatNumber(quality.proposed)} propostos${quality.embedding_model ? `, modelo ${quality.embedding_model}` : ''})`
          return (
            <>
              <p>{measured}</p>
              {quality.reason && <p className="text-muted-foreground">{quality.reason}</p>}
            </>
          )
        }}
      />
    </SectionCard>
  )
}

function IdealTagSection({ runs }: ReportSectionsProps) {
  return (
    <SectionCard
      title="Tag ideal"
      description="Antes de escolher na lista, o modelo diz a tag que daria à mídia se pudesse escrever qualquer uma. Aqui a tag ideal é comparada com as tags que a mídia já tem no acervo, nos grupos com a lista inteira."
      runs={runs}
    >
      <MetricRow
        runs={runs}
        label="Ideal exata"
        description="Das mídias, em quantas a tag ideal é uma das que o acervo já tem."
        hint={
          <>
            <p>
              A cada 100 mídias, em quantas a tag que o modelo achou ideal é exatamente uma das tags
              da mídia. Exemplo: "164 de 200 mídias (82%)" quer dizer que, em 164 das 200 mídias
              contadas, a ideal do modelo bate com o acervo.
            </p>
            <p>
              Quanto maior, melhor. Grupo sem tag ideal (do nível das fotos parecidas ou respondido
              antes da tag ideal existir) conta como não acertado.
            </p>
          </>
        }
        cell={({ ideal }) => (
          <>
            <p>{rateText(ideal.exact, 'mídias')}</p>
            {ideal.without_ideal > 0 && (
              <p className="text-muted-foreground">
                {formatCount(ideal.without_ideal, 'grupo', 'grupos')} sem tag ideal
              </p>
            )}
          </>
        )}
      />
      <MetricRow
        runs={runs}
        label="Ideal no ramo"
        description="Como a exata, e também vale a ideal que cai no mesmo ramo de uma tag da mídia."
        hint={
          <>
            <p>
              Conta como acerto a ideal que fica no mesmo ramo da árvore de uma tag da mídia, mesmo
              com outro nome. Exemplo: a ideal "Evento/Festa" e a tag da mídia "Evento/Natal" estão
              no ramo "Evento".
            </p>
            <p>
              Fica sempre igual ou acima da ideal exata. Se a exata é baixa e a do ramo é alta, o
              modelo entende o tipo do assunto, mas erra o nome.
            </p>
          </>
        }
        cell={({ ideal }) => rateText(ideal.branch, 'mídias')}
      />
      <MetricRow
        runs={runs}
        label="Nome da ideal no inédito"
        description="De 0 (nada a ver) a 1 (mesmo sentido), a média da parecença do nome da ideal com o da tag escondida."
        hint={
          <>
            <p>
              Nos grupos de evento inédito simulado, a tag certa saiu da lista e o modelo só tem a
              ideal para chegar perto dela. A parecença usa o mesmo cálculo do nome novo: cada nome
              vira uma lista de números (o embedding) e se mede o ângulo entre as listas.
            </p>
            <p>
              Quanto mais perto de 1, melhor; acima de 0,7 costuma ser o mesmo assunto. Amostra
              pequena engana: "0,90 em 2 nomes" pesa pouco.
            </p>
          </>
        }
        cell={({ ideal }) => {
          const quality = ideal.unseen_name
          if (quality.proposed === 0) return NO_UNSEEN_GROUPS
          const measured =
            quality.mean_similarity === null
              ? 'não medido'
              : `${formatSimilarity(quality.mean_similarity)} (média de ${formatCount(quality.measured, 'nome', 'nomes')} de ${formatNumber(quality.proposed)} ideais${quality.embedding_model ? `, modelo ${quality.embedding_model}` : ''})`
          return (
            <>
              <p>{measured}</p>
              {quality.reason && <p className="text-muted-foreground">{quality.reason}</p>}
            </>
          )
        }}
      />
    </SectionCard>
  )
}

function EffortSection({ runs }: ReportSectionsProps) {
  return (
    <SectionCard
      title="Esforço na Revisão"
      description="Quantos grupos a Revisão aprovaria com um clique, nos grupos com a lista de tags inteira."
      runs={runs}
    >
      <MetricRow
        runs={runs}
        label="Grupos aprovados em um clique"
        description="Grupos em que toda mídia recebeu uma tag que o acervo confirma."
        hint={
          <>
            <p>
              Um grupo só se aprova sem mexer quando todas as mídias dele ficaram com a tag certa.
              Exemplo: "150 de 200 (75%)" quer dizer que 150 dos 200 grupos passam direto e 50 pedem
              correção.
            </p>
            <p>
              Quanto maior, menos trabalho na Revisão. Um grupo com uma só mídia errada já conta
              como não aprovado, então o número fica abaixo do acerto exato.
            </p>
          </>
        }
        cell={({ one_click: oneClick }) =>
          oneClick.total === 0
            ? 'sem resposta contada'
            : `${formatProportion(oneClick.hits, oneClick.total)} grupos`
        }
      />
      <MetricRow
        runs={runs}
        label="Grupos que pedem atenção"
        description="Grupos que a Revisão marcaria como Precisa de atenção, e o acerto dentro e fora da marca."
        hint={
          <>
            <p>
              A Revisão marca o grupo quando o modelo tem pouca confiança, pede um complemento,
              propõe uma tag nova ou escolhe uma tag diferente da que as fotos parecidas apontam com
              folga (60% do voto ou mais). Exemplo: "30 de 200 (15%)" quer dizer que 30 dos 200
              grupos chegam marcados e os outros 170 chegam sem marca.
            </p>
            <p>
              A marca é boa quando separa o que o modelo erra do que ele acerta: o acerto exato fora
              da marca deve ser bem maior que dentro dela. Exemplo: "96% fora" contra "40% dentro"
              quer dizer que o que chega sem marca pode ser aprovado quase sem olhar. Se os dois
              ficam parecidos, a marca não ajuda a escolher onde olhar. Dentro da marca, com poucas
              mídias, a porcentagem balança: confira o tamanho da amostra.
            </p>
          </>
        }
        cell={({ attention }) =>
          attention.groups.total === 0 ? (
            'sem resposta contada'
          ) : (
            <ul>
              <li>
                Com a marca: {formatProportion(attention.groups.hits, attention.groups.total)}{' '}
                grupos
              </li>
              <li>Acerto exato dentro da marca: {rateText(attention.flagged_exact, 'mídias')}</li>
              <li>Acerto exato fora da marca: {rateText(attention.unflagged_exact, 'mídias')}</li>
            </ul>
          )
        }
      />
    </SectionCard>
  )
}

function LevelZeroTable({ rows }: { rows: Report['level_zero'] }) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>
            <MetricLabel
              label="Corte"
              description="A parcela dos votos que a tag mais votada precisa ter para valer."
              hint={
                <>
                  <p>
                    Cada foto parecida da Biblioteca vota na tag dela. O corte é a parcela mínima
                    dos votos que a tag líder precisa ter, e ela ainda precisa passar da segunda
                    colocada por 20 pontos percentuais.
                  </p>
                  <p>
                    Exemplo: com corte 0,80, a tag que tem 8 de 10 votos e a segunda com 1 de 10
                    resolve o grupo; 6 de 10 contra 5 de 10 não resolve. Corte maior resolve menos
                    grupos e erra menos.
                  </p>
                </>
              }
            />
          </TableHead>
          <TableHead>
            <MetricLabel
              label="Cobertura"
              description="Das mídias avaliadas, as que o nível 0 resolve sem o modelo."
              hint={
                <>
                  <p>
                    Mede quanto trabalho o modelo deixa de fazer. Quanto maior, mais mídias já saem
                    com tag sem chamar o modelo de visão.
                  </p>
                  <p>
                    Exemplo: "40 de 100 (40%)" quer dizer que 40 mídias foram resolvidas pelas fotos
                    parecidas e as outras 60 iriam ao modelo.
                  </p>
                </>
              }
            />
          </TableHead>
          <TableHead>
            <MetricLabel
              label="Precisão"
              description="Das mídias resolvidas, as que receberam a tag exata certa."
              hint={
                <>
                  <p>
                    Mede se a tag do nível 0 é confiável. Só conta as mídias que o corte resolveu; a
                    tag certa é a tag exata que a foto já tem no digiKam.
                  </p>
                  <p>
                    Exemplo: "38 de 40 (95%)" quer dizer que, das 40 mídias resolvidas, 38 têm a tag
                    que o nível 0 deu. A partir de 95% com 30 mídias resolvidas é um corte bom;
                    abaixo de 90%, a Revisão corrige muita tag.
                  </p>
                </>
              }
            />
          </TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((row) => (
          <TableRow key={row.cutoff}>
            <TableCell>
              {CUTOFF.format(row.cutoff)}{' '}
              {row.is_default && <Badge variant="secondary">Padrão</Badge>}
            </TableCell>
            <TableCell>{formatProportion(row.coverage.hits, row.coverage.total)}</TableCell>
            <TableCell>{formatProportion(row.precision.hits, row.precision.total)}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}

function LevelZeroSection({ runs }: ReportSectionsProps) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Nível 0: fotos parecidas sem o modelo</CardTitle>
        <CardDescription>
          Em cada corte, quantas mídias as fotos parecidas resolvem sozinhas e quantas dessas
          recebem a tag exata certa. O corte padrão é o menor com 95% de precisão e ao menos 30
          mídias resolvidas; sem nenhum, vale 0,80. Só entram os grupos com a lista de tags inteira.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {runs.map(({ run, report }) => (
          <div key={run.id} className="flex flex-col gap-2">
            {runs.length > 1 && (
              <p className="text-sm font-medium">
                Rodada {run.id} · {run.model}
              </p>
            )}
            <LevelZeroTable rows={report.level_zero} />
          </div>
        ))}
      </CardContent>
    </Card>
  )
}

function SimilarPhotosSection({ runs }: ReportSectionsProps) {
  return (
    <SectionCard
      title="Fotos parecidas"
      description="Se a rodada deu ao modelo as tags das fotos parecidas do acervo e quantas fotos o índice tinha."
      runs={runs}
    >
      <MetricRow
        runs={runs}
        label="Fotos parecidas na rodada"
        description="Ligadas ou desligadas, e o tamanho do índice que serviu de comparação."
        hint={
          <>
            <p>
              Com as fotos parecidas ligadas, cada grupo é comparado com as fotos da Biblioteca que
              já têm tag, e o modelo recebe as tags mais votadas. Na medição, as fotos do próprio
              grupo e as tiradas a até 2 dias dele ficam de fora do voto, para simular um evento que
              o acervo ainda não viu.
            </p>
            <p>
              O índice é o número de fotos da Biblioteca comparadas. Exemplo: "índice de 1.200
              fotos". Com poucas fotos (dezenas), o voto balança e ajuda pouco; compare rodadas só
              quando o índice tem tamanho parecido.
            </p>
          </>
        }
        cell={(_report, run) => {
          if (!run.similar_photos) return 'desligadas nesta rodada'
          if (run.index_photos === null) {
            return (
              <p className="text-muted-foreground">
                {run.similar_note ?? 'sem índice nesta rodada'}
              </p>
            )
          }
          return `ligadas, índice de ${formatCount(run.index_photos, 'foto', 'fotos')}`
        }}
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
          Nos grupos com a lista inteira, uma tag que o acervo não tem não confere, então não conta
          como acerto; nos grupos de evento inédito, a tag nova é o esperado e vale pelo ramo (seção
          própria). Número alto fora deles pode indicar que a lista de tags não cobre o seu acervo,
          ou um modelo que inventa tag demais.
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
      <LevelZeroSection runs={runs} />
      <SimulationSection runs={runs} />
      <UnseenSection runs={runs} />
      <NameQualitySection runs={runs} />
      <IdealTagSection runs={runs} />
      <EffortSection runs={runs} />
      <SimilarPhotosSection runs={runs} />
      <GroupsSection runs={runs} />
      <FailuresSection runs={runs} />
      <TimingSection runs={runs} />
      <TagsSection runs={runs} />
    </div>
  )
}
