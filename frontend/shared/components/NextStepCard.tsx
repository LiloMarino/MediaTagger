import { ArrowRightIcon } from 'lucide-react'
import { Link } from 'react-router'

import { buttonVariants } from '@/shared/components/ui/button'
import { cn } from '@/shared/lib/utils'

type NextStepCardProps = {
  to: string
  // O nome da etapa seguinte.
  step: string
  // A contagem dela numa frase; sem ela (ainda carregando), o cartão mostra só o nome.
  summary?: string
  // O texto do botão: "Ir para a Limpeza".
  action: string
}

// O fim da tela de uma etapa: o cartão inteiro leva à próxima etapa do fluxo.
export function NextStepCard({ to, step, summary, action }: NextStepCardProps) {
  return (
    <Link
      to={to}
      className="group/next flex items-center gap-4 rounded-xl bg-card px-4 py-3.5 text-sm text-card-foreground ring-1 ring-foreground/10 outline-none hover:ring-foreground/25 focus-visible:ring-3 focus-visible:ring-ring/50"
    >
      <div className="flex min-w-0 flex-col">
        <span className="text-xs text-muted-foreground">Próxima etapa</span>
        <span className="text-[15px] font-semibold">{step}</span>
        {summary && <span className="text-sm text-muted-foreground">{summary}</span>}
      </div>
      <span className={cn(buttonVariants(), 'ml-auto group-hover/next:bg-primary/80')}>
        {action}
        <ArrowRightIcon aria-hidden />
      </span>
    </Link>
  )
}
