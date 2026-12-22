import type { LibraryMode } from '@/shared/api/config'
import type { ConfigField } from '@/shared/api/configField'
import { ConfigFieldHeader } from '@/shared/components/ConfigFieldHeader'
import { Field, FieldDescription } from '@/shared/components/ui/field'
import { cn } from '@/shared/lib/utils'

type LibraryModeFieldProps = {
  field: ConfigField<LibraryMode>
}

const OPTIONS: { value: LibraryMode; title: string; description: string }[] = [
  {
    value: 'digikam',
    title: 'Sim, uso o digiKam',
    description:
      'O app só sugere as tags. A árvore de tags e o acervo continuam no digiKam, que lê as tags dos sidecars.',
  },
  {
    value: 'folders',
    title: 'Não uso o digiKam',
    description:
      'O app cuida da lista de tags (criar, renomear, apagar) e organiza a Biblioteca em pastas por ano e por evento.',
  },
]

// A pergunta do modo, no assistente e na Configuração: com ou sem o digiKam.
export function LibraryModeField({ field }: LibraryModeFieldProps) {
  return (
    <Field>
      <ConfigFieldHeader label="Você usa o digiKam?" status={field.status} />
      <div role="radiogroup" aria-label="Você usa o digiKam?" className="grid gap-2 sm:grid-cols-2">
        {OPTIONS.map((option) => {
          const checked = field.draft === option.value
          return (
            <button
              key={option.value}
              type="button"
              role="radio"
              aria-checked={checked}
              onClick={() => !checked && field.change(option.value)}
              className={cn(
                'flex flex-col gap-1 rounded-lg p-3 text-left ring-1 ring-foreground/10 outline-none hover:bg-muted/50 focus-visible:ring-3 focus-visible:ring-ring/50',
                checked && 'bg-muted ring-2 ring-selection',
              )}
            >
              <span className="text-sm font-medium">{option.title}</span>
              <span className="text-xs text-muted-foreground">{option.description}</span>
            </button>
          )
        })}
      </div>
      {field.error && <FieldDescription>{field.error}</FieldDescription>}
    </Field>
  )
}
