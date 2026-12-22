import {
  ChevronRightIcon,
  HistoryIcon,
  SlidersHorizontalIcon,
  TagsIcon,
  Trash2Icon,
} from 'lucide-react'
import type { ReactNode } from 'react'
import { NavLink } from 'react-router'

import { useLibraryMode } from '@/shared/api/config'
import { type FlowCounts, useFlow } from '@/shared/api/flow'
import { buttonVariants } from '@/shared/components/ui/button'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/shared/components/ui/tooltip'
import { formatCount, formatNumber, formatPercent } from '@/shared/lib/format'
import { cn } from '@/shared/lib/utils'

import { BrandMark } from './BrandMark'
import { TaskPanel } from './TaskPanel'

type FlowStep = {
  to: string
  label: string
  // A linha de contagem: o valor vem sempre; a palavra que o explica some na janela estreita.
  count: (flow: FlowCounts) => { value: string; words: string }
}

// As etapas na ordem de uso.
const FLOW_STEPS: FlowStep[] = [
  {
    to: '/inventory',
    label: 'Entrada',
    count: (flow) => ({ value: formatNumber(flow.inbox), words: ' na pasta' }),
  },
  {
    to: '/duplicates',
    label: 'Duplicatas',
    count: (flow) =>
      flow.duplicates === null
        ? { value: 'falta buscar', words: '' }
        : {
            value: formatNumber(flow.duplicates),
            words: flow.duplicates === 1 ? ' marcada' : ' marcadas',
          },
  },
  {
    to: '/cleanup',
    label: 'Limpeza',
    count: (flow) => ({
      value: formatNumber(flow.cleanup),
      words: flow.cleanup === 1 ? ' marcada' : ' marcadas',
    }),
  },
  {
    to: '/classification',
    label: 'Classificação',
    count: (flow) =>
      flow.classifying
        ? {
            value: formatPercent(flow.classifying.done, flow.classifying.total),
            words: ' · rodando',
          }
        : {
            value: formatNumber(flow.waiting),
            words: flow.waiting === 1 ? ' espera resposta' : ' esperam resposta',
          },
  },
  {
    to: '/review',
    label: 'Revisão',
    count: (flow) => ({ value: formatNumber(flow.to_review), words: ' a revisar' }),
  },
  {
    to: '/apply',
    label: 'Aplicar',
    count: (flow) => ({
      value: formatNumber(flow.ready),
      words: flow.ready === 1 ? ' pronta' : ' prontas',
    }),
  },
]

type FlowLinkProps = { step: FlowStep; flow: FlowCounts | undefined }

function FlowLink({ step, flow }: FlowLinkProps) {
  const count = flow ? step.count(flow) : null
  return (
    <NavLink
      to={step.to}
      className={({ isActive }) =>
        cn(
          'flex min-w-0 flex-col justify-center border-y-[3px] border-transparent px-3.5 whitespace-nowrap outline-none hover:bg-bar-2 focus-visible:bg-bar-2',
          isActive && 'border-b-selection',
        )
      }
    >
      {({ isActive }) => (
        <>
          <span className="text-[0.84rem] leading-tight font-semibold">{step.label}</span>
          <span
            className={cn(
              'text-xs leading-tight text-muted-foreground',
              isActive && 'text-selection',
            )}
          >
            {count ? (
              <>
                {count.value}
                <span className="max-[1180px]:hidden">{count.words}</span>
              </>
            ) : (
              <>&nbsp;</>
            )}
          </span>
        </>
      )}
    </NavLink>
  )
}

type IconLinkProps = { to: string; label: string; tip: ReactNode; children: ReactNode }

function IconLink({ to, label, tip, children }: IconLinkProps) {
  return (
    <Tooltip>
      <TooltipTrigger
        render={
          <NavLink
            to={to}
            aria-label={label}
            className={({ isActive }) =>
              cn(
                buttonVariants({ variant: 'ghost', size: 'icon' }),
                'size-[34px] text-muted-foreground',
                isActive && 'bg-muted text-foreground',
              )
            }
          />
        }
      >
        {children}
      </TooltipTrigger>
      <TooltipContent side="bottom">{tip}</TooltipContent>
    </Tooltip>
  )
}

// A barra de cima: a marca, as etapas do fluxo com a contagem de cada uma e, à direita, a
// Lixeira, o Histórico, a Configuração e, sem o digiKam, as Tags.
export function TopBar() {
  const { data: flow } = useFlow()
  const mode = useLibraryMode()

  return (
    <header className="surface-bar sticky top-0 z-40 flex h-(--top-bar-height) items-center gap-4 px-[18px]">
      {/* Marca */}
      <NavLink
        to="/"
        end
        className="flex items-center gap-2.5 rounded-lg pr-2.5 text-base font-bold tracking-tight outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
      >
        <BrandMark />
      </NavLink>

      {/* Etapas do fluxo */}
      <nav aria-label="Fluxo" className="flex h-full items-stretch gap-0.5">
        {FLOW_STEPS.map((step, index) => (
          <div key={step.to} className="flex items-stretch gap-0.5">
            {index > 0 && (
              <ChevronRightIcon
                aria-hidden
                className="size-3.5 self-center text-muted-foreground/60"
              />
            )}
            <FlowLink step={step} flow={flow} />
          </div>
        ))}
      </nav>

      {/* Tarefa em andamento */}
      <div className="flex flex-1 justify-end">
        <TaskPanel />
      </div>

      {/* Tags (sem o digiKam), Lixeira, Histórico e Configuração */}
      <div className="flex items-center gap-0.5">
        {mode === 'folders' && (
          <IconLink to="/tags" label="Tags" tip="Tags">
            <TagsIcon />
          </IconLink>
        )}
        <IconLink
          to="/trash"
          label="Lixeira"
          tip={flow ? `Lixeira (${formatCount(flow.trash, 'mídia', 'mídias')})` : 'Lixeira'}
        >
          <Trash2Icon />
        </IconLink>
        <IconLink to="/history" label="Histórico" tip="Histórico">
          <HistoryIcon />
        </IconLink>
        <IconLink to="/config" label="Configuração" tip="Configuração">
          <SlidersHorizontalIcon />
        </IconLink>
      </div>
    </header>
  )
}
