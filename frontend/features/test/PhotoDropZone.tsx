import { ImageUp } from 'lucide-react'
import { useState } from 'react'

import { cn } from '@/shared/lib/utils'

type PhotoDropZoneProps = {
  disabled: boolean
  onPhoto: (file: File) => void
}

export function PhotoDropZone({ disabled, onPhoto }: PhotoDropZoneProps) {
  const [isDragging, setIsDragging] = useState(false)

  return (
    <label
      className={cn(
        'flex cursor-pointer flex-col items-center gap-2 rounded-xl border-2 border-dashed px-6 py-10 text-center text-sm text-muted-foreground transition-colors hover:bg-muted/50',
        isDragging && 'border-ring bg-muted/50',
        disabled && 'pointer-events-none opacity-50',
      )}
      onDragOver={(event) => {
        event.preventDefault()
        setIsDragging(true)
      }}
      onDragLeave={() => setIsDragging(false)}
      onDrop={(event) => {
        event.preventDefault()
        setIsDragging(false)
        const file = event.dataTransfer.files[0]
        if (file) onPhoto(file)
      }}
    >
      <ImageUp className="size-6" aria-hidden />
      <span>Arraste uma foto para cá ou clique para escolher.</span>
      <input
        type="file"
        className="sr-only"
        accept="image/*,.heic,.heif"
        disabled={disabled}
        onChange={(event) => {
          const file = event.target.files?.[0]
          if (file) onPhoto(file)
          // Escolher a mesma foto de novo dispara outra classificação.
          event.target.value = ''
        }}
      />
    </label>
  )
}
