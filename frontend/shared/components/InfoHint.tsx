import { InfoIcon } from 'lucide-react'
import type { ReactNode } from 'react'

import { Button } from '@/shared/components/ui/button'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/shared/components/ui/tooltip'

// A dica de uma métrica: a definição e como ler, num balão ao lado do nome.
export function InfoHint({ children }: { children: ReactNode }) {
  return (
    <Tooltip>
      <TooltipTrigger
        render={<Button variant="ghost" size="icon-xs" aria-label="Como ler esta métrica" />}
      >
        <InfoIcon />
      </TooltipTrigger>
      <TooltipContent variant="hint">{children}</TooltipContent>
    </Tooltip>
  )
}
