import type { LucideIcon } from 'lucide-react'
import { ArrowLeftIcon } from 'lucide-react'
import { Fragment, type ReactNode } from 'react'
import { Link } from 'react-router'

import { Button } from '@/shared/components/ui/button'

type PageHeaderProps = {
  title: ReactNode
  description?: ReactNode
  // O botão do canto direito, na linha do título.
  action?: ReactNode
  // A etapa anterior, à esquerda da trilha.
  back?: { to: string; label: string }
  // As telas relacionadas, à direita da trilha, separadas por "·".
  related?: { to: string; label: string; icon: LucideIcon }[]
}

// O cabeçalho de toda tela: a trilha com os atalhos para as vizinhas, o título e a frase que diz
// o que a tela faz. Sem atalhos, a trilha não aparece.
export function PageHeader({ title, description, action, back, related = [] }: PageHeaderProps) {
  const hasTrail = back !== undefined || related.length > 0

  return (
    <div className="flex flex-col gap-1">
      {/* Trilha */}
      {hasTrail && (
        <nav aria-label="Telas vizinhas" className="flex items-center gap-1.5">
          {back && (
            <Button variant="nav" nativeButton={false} render={<Link to={back.to} />}>
              <ArrowLeftIcon aria-hidden />
              {back.label}
            </Button>
          )}
          <div className="ml-auto flex items-center gap-1.5">
            {related.map(({ to, label, icon: Icon }, index) => (
              <Fragment key={to}>
                {index > 0 && (
                  <span aria-hidden className="text-sm text-muted-foreground/60">
                    ·
                  </span>
                )}
                <Button variant="nav" nativeButton={false} render={<Link to={to} />}>
                  <Icon aria-hidden />
                  {label}
                </Button>
              </Fragment>
            ))}
          </div>
        </nav>
      )}

      {/* Título */}
      <div className="flex items-center justify-between gap-4">
        <h1 className="font-heading text-xl font-semibold">{title}</h1>
        {action}
      </div>

      {/* Descrição */}
      {description && <p className="text-sm text-muted-foreground">{description}</p>}
    </div>
  )
}
