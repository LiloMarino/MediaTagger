import type { ReactNode } from 'react'

import { formatNumber, formatProportion } from '@/pages/format'
import { InfoHint } from '@/pages/InfoHint'

type CountRowProps = {
  label: string
  count: number
  // O total de que a contagem é parte; sem ele, a linha mostra só o número.
  of?: number
  hint: ReactNode
}

export function CountRow({ label, count, of, hint }: CountRowProps) {
  return (
    <div className="flex items-center justify-between gap-4">
      <span className="flex items-center gap-1.5">
        {label}
        <InfoHint>{hint}</InfoHint>
      </span>
      <span className="font-medium">
        {of === undefined ? formatNumber(count) : formatProportion(count, of)}
      </span>
    </div>
  )
}
