import type { EventsBranchInfo } from '@/shared/api/classification'
import type { ConfigField } from '@/shared/api/configField'
import { ConfigFieldHeader } from '@/shared/components/ConfigFieldHeader'
import { Field, FieldDescription, FieldError } from '@/shared/components/ui/field'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/shared/components/ui/select'

type EventsBranchFieldProps = {
  id: string
  info: EventsBranchInfo
  field: ConfigField<string | null>
}

// O ramo da árvore do digiKam cujas filhas são os eventos; o calendário do lote e da medição
// procura as tags dele. Sem escolha salva, vale o que as fotos indicam (`effective`).
export function EventsBranchField({ id, info, field }: EventsBranchFieldProps) {
  const value = field.draft ?? info.effective
  const options = info.branches.map((branch) => ({
    value: branch,
    label: branch === info.deduced ? `${branch} (o que as suas fotos indicam)` : branch,
  }))

  return (
    <Field data-invalid={field.error !== null || undefined}>
      <ConfigFieldHeader label="Ramo dos eventos" htmlFor={id} status={field.status} />
      <Select items={options} value={value} onValueChange={(chosen) => field.change(chosen)}>
        <SelectTrigger id={id} className="w-full" aria-label="Ramo dos eventos">
          <SelectValue placeholder="Escolha um ramo" />
        </SelectTrigger>
        <SelectContent>
          {options.map((option) => (
            <SelectItem key={option.value} value={option.value}>
              {option.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      {field.error ? (
        <FieldError>{field.error}</FieldError>
      ) : (
        <FieldDescription>
          As tags desse ramo são os eventos (Natal, aniversário…). Com eles, o modelo recebe a lista
          de eventos de outros anos perto do dia das fotos.
        </FieldDescription>
      )}
    </Field>
  )
}
