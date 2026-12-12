import { cn } from 'cn'
import * as React from 'react'

type PhotoMountProps = Omit<React.ComponentProps<'figure'>, 'children'> & {
  selected?: boolean
  // A legenda embaixo da moldura (hora, o que muda na foto).
  caption?: React.ReactNode
  // A miniatura, que preenche o quadro da moldura.
  children: React.ReactNode
}

// A foto como um slide: miniatura na moldura branca, legenda embaixo. Selecionada, a moldura
// ganha o fundo e o contorno âmbar; com o foco do teclado, o contorno engrossa.
function PhotoMount({ selected = false, caption, className, children, ...props }: PhotoMountProps) {
  return (
    <figure
      data-slot="photo-mount"
      data-selected={selected || undefined}
      className={cn(
        'relative flex flex-col rounded-sm bg-card px-1.5 shadow-mount transition-shadow outline-none hover:shadow-mount-hover focus-visible:ring-3 focus-visible:ring-selection data-selected:bg-selection-tint data-selected:ring-2 data-selected:ring-selection data-selected:focus-visible:ring-3',
        className,
      )}
      {...props}
    >
      <div className="mt-1.5 flex aspect-square items-center justify-center overflow-hidden bg-border text-muted-foreground">
        {children}
      </div>
      {caption !== undefined && (
        <figcaption className="py-1.5 text-xs break-all text-muted-foreground">
          {caption}
        </figcaption>
      )}
    </figure>
  )
}

export { PhotoMount }
