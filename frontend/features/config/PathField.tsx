import { useState } from 'react'

import { Button } from '@/shared/components/ui/button'
import { Field, FieldDescription, FieldError, FieldLabel } from '@/shared/components/ui/field'
import { Input } from '@/shared/components/ui/input'

import type { BrowseKind } from './api'
import { PathBrowserDialog } from './PathBrowserDialog'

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
  value: string
  onChange: (value: string) => void
  // Valores prontos para escolher: um clique preenche o campo.
  options?: string[]
  error?: string
}

// Campo de caminho: o texto editável e o botão que abre o navegador de pastas do disco.
export function PathField({
  label,
  description,
  kind,
  extension,
  value,
  onChange,
  options = [],
  error,
}: PathFieldProps) {
  const [browsing, setBrowsing] = useState(false)

  return (
    <Field data-invalid={error ? true : undefined}>
      <FieldLabel>{label}</FieldLabel>
      <div className="flex gap-2">
        <Input
          value={value}
          aria-label={label}
          aria-invalid={error ? true : undefined}
          onChange={(event) => onChange(event.target.value)}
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
              onClick={() => onChange(option)}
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
        onSelect={onChange}
      />
    </Field>
  )
}
