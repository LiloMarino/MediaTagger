import { CheckIcon } from 'lucide-react'
import type { ReactNode } from 'react'

import type { ConfigFieldStatus } from '@/shared/api/configField'
import { FieldLabel } from '@/shared/components/ui/field'

type ConfigFieldHeaderProps = {
  label: string
  htmlFor?: string
  // A dica (InfoHint) ao lado do nome.
  hint?: ReactNode
  status: ConfigFieldStatus
}

// O nome do campo de configuração, a dica e o "Salvo" que aparece depois de gravar.
export function ConfigFieldHeader({ label, htmlFor, hint, status }: ConfigFieldHeaderProps) {
  return (
    <div className="flex items-center gap-1.5">
      <FieldLabel htmlFor={htmlFor}>{label}</FieldLabel>
      {hint}
      <span role="status" className="flex items-center gap-1 text-xs font-normal text-success">
        {status === 'saved' && (
          <>
            <CheckIcon className="size-3.5" />
            Salvo
          </>
        )}
      </span>
    </div>
  )
}
