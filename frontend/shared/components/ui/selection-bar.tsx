import { cn } from 'cn'
import * as React from 'react'

// A barra escura das ações sobre a seleção: dentro dela os botões, o checkbox e o texto usam os
// tokens da barra.
function SelectionBar({ className, ...props }: React.ComponentProps<'div'>) {
  return (
    <div
      data-slot="selection-bar"
      className={cn('surface-bar rounded-lg px-3 py-2 text-sm', className)}
      {...props}
    />
  )
}

export { SelectionBar }
