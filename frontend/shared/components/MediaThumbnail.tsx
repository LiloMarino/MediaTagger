import { cn } from 'cn'
import { FilmIcon, ImageOffIcon } from 'lucide-react'
import { type ComponentProps, type ReactNode, useState } from 'react'

import { PhotoMount } from '@/shared/components/ui/photo-mount'

type MediaThumbnailProps = {
  // `null` onde não há miniatura (mídia sem leitura).
  src: string | null
  video: boolean
  // Sem legenda, a miniatura fica sem o texto embaixo da moldura (a capa de um grupo).
  caption?: string
  // A dica da legenda, para quando ela mostra só parte do que identifica a mídia.
  captionTitle?: string
  selected?: boolean
  tone?: ComponentProps<typeof PhotoMount>['tone']
  badge?: ReactNode
  className?: string
} & Omit<
  ComponentProps<typeof PhotoMount>,
  'children' | 'caption' | 'selected' | 'tone' | 'badge' | 'className'
>

// A miniatura de uma mídia na moldura, com a legenda embaixo; a mídia sem miniatura, ou cuja
// miniatura não carrega, mostra um marcador no lugar.
export function MediaThumbnail({
  src,
  video,
  caption,
  captionTitle,
  selected,
  tone,
  badge,
  className,
  ...props
}: MediaThumbnailProps) {
  // A falha vale para a URL que falhou: uma URL nova tenta carregar de novo.
  const [failedSrc, setFailedSrc] = useState<string | null>(null)
  const showImage = src !== null && failedSrc !== src

  return (
    <PhotoMount
      className={cn('w-32 shrink-0', className)}
      selected={selected}
      tone={tone}
      badge={badge}
      {...props}
      caption={captionTitle ? <span title={captionTitle}>{caption}</span> : caption}
    >
      {showImage ? (
        <img
          src={src}
          alt={caption ?? ''}
          loading="lazy"
          className="size-full object-cover"
          onError={() => setFailedSrc(src)}
        />
      ) : (
        <span className="flex flex-col items-center gap-1 text-xs">
          {video ? <FilmIcon /> : <ImageOffIcon />}
          {video ? 'Vídeo' : 'Sem miniatura'}
        </span>
      )}
    </PhotoMount>
  )
}
