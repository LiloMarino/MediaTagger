import type { ReactNode } from 'react'

import { InfoHint } from './InfoHint'

type SectionHeadingProps = {
  children: ReactNode
  // A dica (InfoHint) ao lado do título.
  hint?: ReactNode
}

// O título de uma seção dentro de um cartão (Sidecars, Biblioteca, Duplicatas).
export function SectionHeading({ children, hint }: SectionHeadingProps) {
  return (
    <h3 className="flex items-center gap-1.5 font-heading text-sm font-medium text-foreground">
      {children}
      {hint && <InfoHint>{hint}</InfoHint>}
    </h3>
  )
}
