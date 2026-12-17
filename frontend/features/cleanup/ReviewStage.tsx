import { FilmIcon, ImageOffIcon } from 'lucide-react'
import { useState } from 'react'

import { formatClock, formatDateTimeShort } from '@/shared/lib/format'
import { baseName } from '@/shared/lib/path'

import { type CleanupPhoto, videoSrc, zoomSrc } from './api'
import { PhotoBadges } from './PhotoBadges'

type ReviewStageProps = {
  photo: CleanupPhoto
  blurLimit: number
  minSide: number
  onOpen: () => void
}

// A mídia da vez, grande e centrada, com o selo do estado sobre ela e a linha de dados embaixo. A
// foto é a prévia de até 1600 px e o clique abre a tela cheia; o vídeo toca ali mesmo no player.
export function ReviewStage({ photo, blurLimit, minSide, onOpen }: ReviewStageProps) {
  const [failed, setFailed] = useState(false)
  const lowRes = photo.reason === 'low_res'
  const video = videoSrc(photo)

  return (
    <>
      {/* Foto */}
      <div className="relative h-[min(58vh,640px)] w-full overflow-hidden rounded-lg bg-foreground">
        {failed ? (
          <p className="flex size-full flex-col items-center justify-center gap-2 text-sm text-background/70">
            {photo.kind === 'video' ? <FilmIcon aria-hidden /> : <ImageOffIcon aria-hidden />}
            Não foi possível carregar a prévia desta mídia.
          </p>
        ) : video ? (
          <video
            key={photo.item_id}
            src={video}
            poster={zoomSrc(photo)}
            controls
            preload="metadata"
            aria-label={photo.relative_path}
            className="size-full object-contain"
            onError={() => setFailed(true)}
          />
        ) : (
          <button
            type="button"
            aria-label="Ampliar a foto"
            className="size-full cursor-zoom-in outline-none focus-visible:ring-3 focus-visible:ring-selection"
            onClick={onOpen}
          >
            <img
              src={zoomSrc(photo)}
              alt={photo.relative_path}
              className="size-full object-contain"
              onError={() => setFailed(true)}
            />
          </button>
        )}
        <div className="absolute top-3 left-3">
          <PhotoBadges photo={photo} />
        </div>
      </div>

      {/* Dados */}
      <p className="flex flex-wrap items-center justify-center gap-x-4 gap-y-1 text-sm text-muted-foreground tabular-nums">
        <span title={photo.relative_path} className="font-semibold text-foreground">
          {baseName(photo.relative_path)}
        </span>
        <span>{formatDateTimeShort(photo.taken_at)}</span>
        {photo.kind === 'video' && photo.duration_seconds !== null && (
          <span>vídeo de {formatClock(photo.duration_seconds)}</span>
        )}
        {photo.width !== null && photo.height !== null && (
          <span className={lowRes ? 'font-medium text-warning-foreground' : undefined}>
            {photo.width} × {photo.height}
            {lowRes && ` (mínimo ${minSide} px)`}
          </span>
        )}
        {photo.sharpness !== null && (
          <span>
            nitidez {photo.sharpness.toFixed(0)} (limite {blurLimit})
          </span>
        )}
        <span>{video ? 'Z para ampliar' : 'Clique ou Z para ampliar'}</span>
      </p>
    </>
  )
}
