import { cva, type VariantProps } from 'class-variance-authority'
import { cn } from 'cn'
import * as React from 'react'

// A barra fica no topo da área de conteúdo, logo abaixo da barra de cima, enquanto a lista
// rola.
const selectionBarVariants = cva('surface-bar rounded-lg px-3 py-2 text-sm', {
  variants: {
    sticky: {
      true: 'sticky top-[calc(var(--top-bar-height)+0.5rem)] z-30',
      false: '',
    },
  },
  defaultVariants: { sticky: false },
})

// A barra escura das ações sobre a seleção: dentro dela os botões, o checkbox e o texto usam os
// tokens da barra.
function SelectionBar({
  className,
  sticky,
  ...props
}: React.ComponentProps<'div'> & VariantProps<typeof selectionBarVariants>) {
  return (
    <div
      data-slot="selection-bar"
      className={cn(selectionBarVariants({ sticky }), className)}
      {...props}
    />
  )
}

export { SelectionBar, selectionBarVariants }
