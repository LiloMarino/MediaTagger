import type { ReactNode } from 'react'

import { InfoHint } from '@/shared/components/InfoHint'

type MetricLabelProps = {
  label: ReactNode
  // Uma frase curta que diz o que a linha mede.
  description: string
  // A definição e como ler, com um exemplo e o que é bom e o que é ruim.
  hint: ReactNode
}

export function MetricLabel({ label, description, hint }: MetricLabelProps) {
  return (
    <div className="flex flex-col gap-0.5 whitespace-normal">
      <span className="flex items-center gap-1.5 font-medium">
        {label}
        <InfoHint>{hint}</InfoHint>
      </span>
      <span className="text-xs font-normal text-muted-foreground">{description}</span>
    </div>
  )
}
