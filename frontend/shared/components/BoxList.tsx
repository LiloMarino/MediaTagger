import { cn } from 'cn'
import type { ComponentProps } from 'react'

type BoxListProps = ComponentProps<'ul'> & {
  // Com muitas linhas, a lista rola dentro da própria caixa.
  scroll?: boolean
}

// Uma lista curta numa caixa com borda, para as linhas de um cartão (tags, anos, arquivos).
export function BoxList({ scroll = false, className, ...props }: BoxListProps) {
  return (
    <ul
      className={cn(
        'flex flex-col gap-1 rounded-lg border p-2',
        scroll && 'max-h-64 overflow-y-auto',
        className,
      )}
      {...props}
    />
  )
}
