import { FilmIcon, ImageOffIcon } from 'lucide-react'
import { useState } from 'react'

import { PhotoMount } from '@/shared/components/ui/photo-mount'

type MediaThumbnailProps = {
  // `null` onde não há miniatura (vídeo, foto sem leitura).
  src: string | null
  video: boolean
  caption: string
  selected?: boolean
}

// A miniatura de uma mídia na moldura, com a legenda embaixo; vídeo e miniatura que não carrega
// mostram um marcador no lugar.
export function MediaThumbnail({ src, video, caption, selected }: MediaThumbnailProps) {
  const [failed, setFailed] = useState(false)
  const showImage = src !== null && !video && !failed

  return (
    <PhotoMount className="w-32 shrink-0" selected={selected} caption={caption}>
      {showImage ? (
        <img
          src={src}
          alt={caption}
          loading="lazy"
          className="size-full object-cover"
          onError={() => setFailed(true)}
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
