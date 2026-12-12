import { FilmIcon, ImageOffIcon } from 'lucide-react'
import { useState } from 'react'

type MediaThumbnailProps = {
  // `null` onde não há miniatura (vídeo, foto sem leitura).
  src: string | null
  video: boolean
  caption: string
}

// A miniatura de uma mídia com a legenda embaixo; vídeo e miniatura que não carrega mostram um
// marcador no lugar.
export function MediaThumbnail({ src, video, caption }: MediaThumbnailProps) {
  const [failed, setFailed] = useState(false)
  const showImage = src !== null && !video && !failed

  return (
    <figure className="flex w-32 shrink-0 flex-col gap-1">
      <div className="flex size-32 items-center justify-center overflow-hidden rounded-md bg-muted text-muted-foreground">
        {showImage ? (
          <img
            src={src}
            alt={caption}
            loading="lazy"
            className="size-full object-contain"
            onError={() => setFailed(true)}
          />
        ) : (
          <span className="flex flex-col items-center gap-1 text-xs">
            {video ? <FilmIcon /> : <ImageOffIcon />}
            {video ? 'Vídeo' : 'Sem miniatura'}
          </span>
        )}
      </div>
      <figcaption className="text-xs break-all text-muted-foreground">{caption}</figcaption>
    </figure>
  )
}
