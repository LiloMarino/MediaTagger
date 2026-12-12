import type { AppConfig } from '@/shared/api/config'
import type { ConfigField } from '@/shared/api/configField'
import { PathField } from '@/shared/components/PathField'

type DatabaseFieldProps = {
  field: ConfigField<AppConfig['digikam']['database']>
}

// O banco do digiKam não pertence a uma etapa só: todas as que leem a coleção usam este.
export function DatabaseField({ field }: DatabaseFieldProps) {
  return (
    <PathField
      label="Banco do digiKam"
      description="O arquivo digikam4.db."
      kind="file"
      extension=".db"
      field={field}
    />
  )
}
