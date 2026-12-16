import { cn } from 'cn'

// A altura máxima do quadro e a da mídia dentro dele andam juntas.
const SIZES = {
  default: { frame: 'max-h-[65vh]', image: 'max-h-[65vh]' },
  compact: { frame: 'max-h-[45vh]', image: 'max-h-[45vh]' },
  large: { frame: 'max-h-[80vh]', image: 'max-h-[80vh]' },
} as const

type PreviewImageProps = {
  // A prévia de até 1600 px servida pela API; num vídeo, é a capa do player.
  src: string
  // O arquivo do vídeo, que o player pede aos trechos; vazio numa foto.
  videoSrc?: string
  alt: string
  size?: keyof typeof SIZES
  className?: string
}

// A prévia grande de uma mídia, centrada no quadro, sem cortar nem esticar.
export function PreviewImage({
  src,
  videoSrc,
  alt,
  size = 'default',
  className,
}: PreviewImageProps) {
  return (
    <div
      className={cn(
        'flex items-center justify-center overflow-hidden rounded-lg bg-border',
        SIZES[size].frame,
        className,
      )}
    >
      {videoSrc ? (
        <video
          src={videoSrc}
          poster={src}
          controls
          preload="metadata"
          aria-label={alt}
          className={cn('object-contain', SIZES[size].image)}
        />
      ) : (
        <img src={src} alt={alt} className={cn('object-contain', SIZES[size].image)} />
      )}
    </div>
  )
}
