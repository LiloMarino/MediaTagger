import { useState } from 'react'

import type { BrowseKind } from '@/shared/api/browse'
import { type ConfigField, TEXT_SAVE_DELAY_MS } from '@/shared/api/configField'
import { ConfigFieldHeader } from '@/shared/components/ConfigFieldHeader'
import { PathBrowserDialog } from '@/shared/components/PathBrowserDialog'
import { Button } from '@/shared/components/ui/button'
import { Field, FieldDescription, FieldError } from '@/shared/components/ui/field'
import { Input } from '@/shared/components/ui/input'

// A pasta onde o navegador abre: a própria pasta ou, no modo arquivo, a que contém o arquivo.
function browserStartPath(value: string, kind: BrowseKind): string {
  const path = value.trim()
  if (kind === 'folder') return path
  const folder = path.replace(/[\\/][^\\/]*$/, '')
  return /^[A-Za-z]:$/.test(folder) ? `${folder}\\` : folder
}

type PathFieldProps = {
  label: string
  description?: string
  kind: BrowseKind
  extension?: string
  // O texto digitado grava ao parar de digitar; o caminho escolhido no navegador ou nas opções
  // grava na hora.
  field: ConfigField<string>
  // Valores prontos para escolher: um clique preenche o campo.
  options?: string[]
}

// Campo de caminho da configuração: o texto editável e o botão que abre o navegador de pastas
// do disco.
export function PathField({
  label,
  description,
  kind,
  extension,
  field,
  options = [],
}: PathFieldProps) {
  const [browsing, setBrowsing] = useState(false)
  const value = field.draft
  const error = field.error ?? undefined
  const choose = (path: string) => field.change(path)

  return (
    <Field data-invalid={error ? true : undefined}>
      <ConfigFieldHeader label={label} status={field.status} />
      <div className="flex gap-2">
        <Input
          value={value}
          aria-label={label}
          aria-invalid={error ? true : undefined}
          onChange={(event) => field.change(event.target.value, { delay: TEXT_SAVE_DELAY_MS })}
          onBlur={() => void field.flush()}
        />
        <Button type="button" variant="outline" onClick={() => setBrowsing(true)}>
          Procurar…
        </Button>
      </div>
      {description && <FieldDescription>{description}</FieldDescription>}
      {options.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {options.map((option) => (
            <Button
              key={option}
              type="button"
              variant={option === value ? 'secondary' : 'outline'}
              size="sm"
              onClick={() => choose(option)}
            >
              {option}
            </Button>
          ))}
        </div>
      )}
      <FieldError>{error}</FieldError>
      <PathBrowserDialog
        open={browsing}
        onOpenChange={setBrowsing}
        kind={kind}
        extension={extension}
        startPath={browserStartPath(value, kind)}
        onSelect={choose}
      />
    </Field>
  )
}
