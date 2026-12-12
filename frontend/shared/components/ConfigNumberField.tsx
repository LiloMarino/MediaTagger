import type { ReactNode } from 'react'

import { type ConfigField, TEXT_SAVE_DELAY_MS } from '@/shared/api/configField'
import { ConfigFieldHeader } from '@/shared/components/ConfigFieldHeader'
import { Field, FieldDescription, FieldError } from '@/shared/components/ui/field'
import { Input } from '@/shared/components/ui/input'

type ConfigNumberFieldProps = {
  id: string
  label: string
  hint?: ReactNode
  description?: string
  // O número grava ao parar de digitar e ao sair do campo; o campo vazio é nulo.
  field: ConfigField<number | null>
  step?: number | 'any'
  min?: number
  className?: string
}

export function ConfigNumberField({
  id,
  label,
  hint,
  description,
  field,
  step,
  min,
  className = 'w-32',
}: ConfigNumberFieldProps) {
  const invalid = field.error !== null

  return (
    <Field data-invalid={invalid || undefined}>
      <ConfigFieldHeader label={label} htmlFor={id} hint={hint} status={field.status} />
      <Input
        id={id}
        type="number"
        step={step}
        min={min}
        className={className}
        value={field.draft ?? ''}
        aria-invalid={invalid || undefined}
        onChange={(event) =>
          field.change(event.target.value === '' ? null : event.target.valueAsNumber, {
            delay: TEXT_SAVE_DELAY_MS,
          })
        }
        onBlur={() => void field.flush()}
      />
      {invalid ? (
        <FieldError>{field.error}</FieldError>
      ) : (
        description && <FieldDescription>{description}</FieldDescription>
      )}
    </Field>
  )
}
