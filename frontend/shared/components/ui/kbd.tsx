import { cn } from 'cn'
import * as React from 'react'

// O atalho de teclado ao lado da ação.
function Kbd({ className, ...props }: React.ComponentProps<'kbd'>) {
  return (
    <kbd
      data-slot="kbd"
      className={cn(
        'inline-flex items-center justify-center rounded-[4px] border border-b-2 border-border bg-muted px-1.5 text-xs leading-normal font-medium text-foreground',
        className,
      )}
      {...props}
    />
  )
}

export { Kbd }
