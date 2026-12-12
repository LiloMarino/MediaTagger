import type { ReactNode } from 'react'

import { type ConfigField, TEXT_SAVE_DELAY_MS } from '@/shared/api/configField'
import { ConfigFieldHeader } from '@/shared/components/ConfigFieldHeader'
import { Field, FieldDescription, FieldError } from '@/shared/components/ui/field'
import { Input } from '@/shared/components/ui/input'
import { Textarea } from '@/shared/components/ui/textarea'

type ConfigTextFieldProps = {
  id: string
  label: string
  hint?: ReactNode
  description?: string
  // O texto grava ao parar de digitar e ao sair do campo.
  field: ConfigField<string>
  type?: 'text' | 'time'
  // Com linhas, o campo é um textarea.
  rows?: number
  className?: string
}

export function ConfigTextField({
  id,
  label,
  hint,
  description,
  field,
  type = 'text',
  rows,
  className,
}: ConfigTextFieldProps) {
  const invalid = field.error !== null
  const shared = {
    id,
    value: field.draft,
    'aria-invalid': invalid || undefined,
    onChange: (event: { target: { value: string } }) =>
      field.change(event.target.value, { delay: TEXT_SAVE_DELAY_MS }),
    onBlur: () => void field.flush(),
  }

  return (
    <Field data-invalid={invalid || undefined}>
      <ConfigFieldHeader label={label} htmlFor={id} hint={hint} status={field.status} />
      {rows ? (
        <Textarea rows={rows} {...shared} />
      ) : (
        <Input type={type} className={className} {...shared} />
      )}
      {invalid ? (
        <FieldError>{field.error}</FieldError>
      ) : (
        description && <FieldDescription>{description}</FieldDescription>
      )}
    </Field>
  )
}
