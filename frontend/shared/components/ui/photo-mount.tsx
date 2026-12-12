import { cva, type VariantProps } from 'class-variance-authority'
import { cn } from 'cn'
import * as React from 'react'

// `discarded` é a moldura de quem vai sair: fundo apagado e a foto esmaecida; o selo e a legenda
// ficam com a cor de sempre.
const photoMountVariants = cva(
  'group/mount relative flex flex-col rounded-sm px-1.5 shadow-mount transition-shadow outline-none hover:shadow-mount-hover focus-visible:ring-3 focus-visible:ring-selection data-selected:bg-selection-tint data-selected:ring-2 data-selected:ring-selection data-selected:focus-visible:ring-3',
  {
    variants: {
      tone: {
        default: 'bg-card',
        discarded: 'bg-muted',
      },
    },
    defaultVariants: { tone: 'default' },
  },
)

type PhotoMountProps = Omit<React.ComponentProps<'figure'>, 'children'> &
  VariantProps<typeof photoMountVariants> & {
    selected?: boolean
    // A legenda embaixo da moldura (hora, o que muda na foto).
    caption?: React.ReactNode
    // O selo no canto do quadro (o motivo da sugestão, a decisão).
    badge?: React.ReactNode
    // A miniatura, que preenche o quadro da moldura.
    children: React.ReactNode
  }

// A foto como um slide: miniatura na moldura branca, legenda embaixo. Selecionada, a moldura
// ganha o fundo e o contorno âmbar; com o foco do teclado, o contorno engrossa.
function PhotoMount({
  selected = false,
  tone,
  caption,
  badge,
  className,
  children,
  ...props
}: PhotoMountProps) {
  return (
    <figure
      data-slot="photo-mount"
      data-selected={selected || undefined}
      data-tone={tone ?? 'default'}
      className={cn(photoMountVariants({ tone }), className)}
      {...props}
    >
      <div className="relative mt-1.5 aspect-square overflow-hidden bg-border text-muted-foreground">
        <div className="flex size-full items-center justify-center group-data-[tone=discarded]/mount:opacity-40">
          {children}
        </div>
        {badge && <div className="absolute top-1 left-1">{badge}</div>}
      </div>
      {caption !== undefined && (
        <figcaption className="truncate py-1.5 text-xs text-muted-foreground">{caption}</figcaption>
      )}
    </figure>
  )
}

export { PhotoMount, photoMountVariants }
