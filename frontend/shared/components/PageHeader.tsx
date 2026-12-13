import type { ReactNode } from 'react'

type PageHeaderProps = {
  title: ReactNode
  description?: ReactNode
  // O botão do canto direito, na linha do título.
  action?: ReactNode
  // Os atalhos para as telas vizinhas, numa linha sob a descrição.
  children?: ReactNode
}

// O cabeçalho de toda tela: título, a frase que diz o que ela faz e os atalhos para as vizinhas.
export function PageHeader({ title, description, action, children }: PageHeaderProps) {
  return (
    <div className="flex flex-col gap-1">
      <div className="flex items-center justify-between gap-4">
        <h1 className="font-heading text-xl font-semibold">{title}</h1>
        {action}
      </div>
      {description && <p className="text-sm text-muted-foreground">{description}</p>}
      {children && <div className="flex gap-2">{children}</div>}
    </div>
  )
}
