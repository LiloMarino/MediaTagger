import { cva, type VariantProps } from 'class-variance-authority'
import { cn } from 'cn'
import * as React from 'react'

const selectionBarVariants = cva('surface-bar rounded-lg px-3 py-2 text-sm', {
  variants: {
    placement: {
      // A barra segue o fluxo da página.
      inline: '',
      // A barra fica no topo da área de conteúdo, logo abaixo da barra de cima, enquanto a lista
      // rola.
      sticky: 'sticky top-[calc(var(--top-bar-height)+0.5rem)] z-30',
      // A barra fica no pé da área de conteúdo, sobre a lista que rola.
      bottom: 'sticky bottom-4 z-30',
      // A barra vive dentro de uma faixa fixa que já a prende: ocupa a largura da faixa, sem
      // flutuar.
      slot: 'w-full',
    },
  },
  defaultVariants: { placement: 'inline' },
})

// A barra escura das ações sobre a seleção: dentro dela os botões, o checkbox e o texto usam os
// tokens da barra.
function SelectionBar({
  className,
  placement,
  ...props
}: React.ComponentProps<'div'> & VariantProps<typeof selectionBarVariants>) {
  return (
    <div
      data-slot="selection-bar"
      className={cn(selectionBarVariants({ placement }), className)}
      {...props}
    />
  )
}

export { SelectionBar, selectionBarVariants }
