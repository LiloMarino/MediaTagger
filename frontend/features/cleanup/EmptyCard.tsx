import type { ReactNode } from 'react'

type EmptyCardProps = {
  title: string
  children: ReactNode
  // Os botões do cartão.
  actions?: ReactNode
}

// O cartão tracejado de uma lista sem nada a mostrar (aba vazia, fim da fila): o que houve e para
// onde seguir.
export function EmptyCard({ title, children, actions }: EmptyCardProps) {
  return (
    <div className="flex flex-col items-start gap-3 rounded-lg border border-dashed p-6">
      <h2 className="font-heading text-base font-medium">{title}</h2>
      <p className="text-sm text-muted-foreground">{children}</p>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  )
}
