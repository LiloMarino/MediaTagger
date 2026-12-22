import { useState } from 'react'

import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/shared/components/ui/select'
import { Skeleton } from '@/shared/components/ui/skeleton'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/shared/components/ui/table'
import { formatCount, formatNumber, formatProportion } from '@/shared/lib/format'

import {
  type DiscoveryCombination,
  type DiscoveryRunInfo,
  useDiscoveryReport,
  useDiscoveryRuns,
} from './api'
import { formatDate } from './format'
import { MetricLabel } from './MetricLabel'
import { RunStatusBadge } from './RunStatusBadge'

const CUTOFF = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 2 })
const PERCENT = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 0 })

const TEXT_LABELS: Record<DiscoveryCombination['text'], string> = {
  description: 'Descrição',
  ideal_tag: 'Tag ideal',
  both: 'As duas juntas',
}

type Rate = { hits: number; total: number }

// Sem nenhum par no total, a taxa não existe.
function formatRate(rate: Rate) {
  return rate.total === 0 ? '—' : formatProportion(rate.hits, rate.total)
}

// "corte 0,20: pelo menos 80% parecidos".
function cutoffMeaning(cutoff: number) {
  return `pelo menos ${PERCENT.format((1 - cutoff) * 100)}% parecidos`
}

const CUTOFF_LABEL = (
  <MetricLabel
    label="Corte"
    description="O quanto dois nomes precisam se parecer para ficar no mesmo grupo."
    hint={
      <>
        <p>
          O modelo de embedding transforma cada texto num vetor, e a parecença entre dois vetores
          vai de 0% a 100%. O corte é o quanto falta para 100%: no corte 0,20, dois nomes (ou dois
          grupos, pela média) se juntam quando são pelo menos 80% parecidos.
        </p>
        <p>Corte maior junta mais; corte menor separa mais.</p>
      </>
    }
  />
)

const EXACT_LABEL = (
  <MetricLabel
    label="Grupos iguais"
    description="Os grupos à mão que saíram com exatamente as mesmas linhas."
    hint={
      <p>
        Um grupo à mão conta quando o agrupamento juntou todas as linhas dele e nenhuma outra. É o
        número que decide o melhor corte e o melhor modelo.
      </p>
    }
  />
)

const PRECISION_LABEL = (
  <MetricLabel
    label="Precisão dos pares"
    description="Dos pares que o agrupamento formou, os que você também juntou."
    hint={
      <>
        <p>
          Um par é duas linhas no mesmo grupo. Precisão baixa quer dizer que o agrupamento junta
          nomes que você separaria.
        </p>
        <p>"—" quando o agrupamento não juntou nenhum par.</p>
      </>
    }
  />
)

const RECALL_LABEL = (
  <MetricLabel
    label="Cobertura dos pares"
    description="Dos pares que você juntou, os que o agrupamento também formou."
    hint={
      <p>
        Cobertura baixa quer dizer que o agrupamento deixa separados nomes que você juntaria, como
        "Praia" e "Litoral".
      </p>
    }
  />
)

function CutoffsTable({ combination }: { combination: DiscoveryCombination }) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>{CUTOFF_LABEL}</TableHead>
          <TableHead className="text-right">Grupos formados</TableHead>
          <TableHead>Grupos iguais</TableHead>
          <TableHead>Precisão dos pares</TableHead>
          <TableHead>Cobertura dos pares</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {combination.cutoffs.map((row) => (
          <TableRow key={row.cutoff}>
            <TableCell>
              {CUTOFF.format(row.cutoff)}{' '}
              <span className="text-xs text-muted-foreground">({cutoffMeaning(row.cutoff)})</span>{' '}
              {row.cutoff === combination.best_cutoff && <Badge variant="secondary">Melhor</Badge>}
            </TableCell>
            <TableCell className="text-right">{formatNumber(row.groups)}</TableCell>
            <TableCell>{formatProportion(row.exact, combination.manual_groups)}</TableCell>
            <TableCell>{formatRate(row.pair_precision)}</TableCell>
            <TableCell>{formatRate(row.pair_recall)}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}

function CombinationRows({
  combination,
  run,
}: {
  combination: DiscoveryCombination
  run: DiscoveryRunInfo
}) {
  const [open, setOpen] = useState(false)
  const best = combination.cutoffs.find((row) => row.cutoff === combination.best_cutoff)

  return (
    <>
      <TableRow>
        <TableCell className="font-medium">{combination.model}</TableCell>
        <TableCell>
          {TEXT_LABELS[combination.text]}
          {combination.rows !== run.rows && (
            <span className="block text-xs text-muted-foreground">
              {formatCount(combination.rows, 'linha tem', 'linhas têm')} este texto
            </span>
          )}
        </TableCell>
        {best ? (
          <>
            <TableCell>
              {CUTOFF.format(best.cutoff)}
              <span className="block text-xs text-muted-foreground">
                {cutoffMeaning(best.cutoff)}
              </span>
            </TableCell>
            <TableCell>{formatProportion(best.exact, combination.manual_groups)}</TableCell>
            <TableCell>{formatRate(best.pair_precision)}</TableCell>
            <TableCell>{formatRate(best.pair_recall)}</TableCell>
            <TableCell className="text-right">
              <Button variant="ghost" size="sm" onClick={() => setOpen((value) => !value)}>
                {open ? 'Esconder os cortes' : 'Ver todos os cortes'}
              </Button>
            </TableCell>
          </>
        ) : (
          <TableCell colSpan={5} className="whitespace-normal text-muted-foreground">
            {combination.error}
          </TableCell>
        )}
      </TableRow>
      {open && best && (
        <TableRow>
          <TableCell colSpan={7} className="bg-muted/40">
            <CutoffsTable combination={combination} />
          </TableCell>
        </TableRow>
      )}
    </>
  )
}

function RunReport({ runId }: { runId: number }) {
  const { data, error } = useDiscoveryReport(runId)

  if (error) return <p className="text-sm text-destructive">{error.message}</p>
  if (!data) return <Skeleton className="h-32 w-full" />

  const { run } = data
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
        <RunStatusBadge status={run.status} />
        <span>
          {formatNumber(run.done)} de {formatNumber(run.total)} combinações de modelo e texto ·{' '}
          {formatCount(run.rows, 'linha', 'linhas')} com grupo à mão em{' '}
          {formatCount(run.manual_groups, 'grupo', 'grupos')} ·{' '}
          <span className="font-mono break-all">{run.csv_path}</span>
        </span>
      </div>
      <p className="text-sm text-muted-foreground">
        Para cada modelo e texto, o melhor corte é o que reproduz mais grupos à mão; no empate, o de
        maior precisão dos pares.
      </p>
      {data.combinations.length === 0 ? (
        <p className="text-sm text-muted-foreground">Ainda nenhum modelo medido.</p>
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Modelo</TableHead>
              <TableHead>Texto</TableHead>
              <TableHead>{CUTOFF_LABEL}</TableHead>
              <TableHead>{EXACT_LABEL}</TableHead>
              <TableHead>{PRECISION_LABEL}</TableHead>
              <TableHead>{RECALL_LABEL}</TableHead>
              <TableHead />
            </TableRow>
          </TableHeader>
          <TableBody>
            {data.combinations.map((combination) => (
              <CombinationRows
                key={`${combination.model}-${combination.text}`}
                combination={combination}
                run={run}
              />
            ))}
          </TableBody>
        </Table>
      )}
    </div>
  )
}

type DiscoveryResultsProps = {
  // A medição que acabou de começar: ela passa a ser a mostrada.
  startedRunId: number | null
}

export function DiscoveryResults({ startedRunId }: DiscoveryResultsProps) {
  const { data: runs, error } = useDiscoveryRuns()
  const [chosen, setChosen] = useState<number | null>(null)
  const [lastStarted, setLastStarted] = useState(startedRunId)
  if (startedRunId !== lastStarted) {
    setLastStarted(startedRunId)
    setChosen(null)
  }

  if (error) return <p className="text-sm text-destructive">{error.message}</p>
  if (!runs || runs.length === 0) return null

  const shownId = chosen ?? startedRunId ?? runs[0].id
  const items = runs.map((run) => ({
    value: run.id,
    label: `${formatDate(run.created_at)} · ${run.models.join(', ')}`,
  }))

  return (
    <section className="flex flex-col gap-3">
      <h3 className="text-sm font-medium">3. Resultado</h3>
      {runs.length > 1 && (
        <Select
          items={items}
          value={shownId}
          onValueChange={(value) => value !== null && setChosen(value)}
        >
          <SelectTrigger aria-label="Medição mostrada" className="w-full max-w-md">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {items.map((item) => (
              <SelectItem key={item.value} value={item.value}>
                {item.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      )}
      <RunReport runId={shownId} />
    </section>
  )
}
