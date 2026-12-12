import type { ConfigResponse } from '@/shared/api/config'
import type { ConfigField } from '@/shared/api/configField'
import { PathField } from '@/shared/components/PathField'
import { FieldGroup } from '@/shared/components/ui/field'

type FolderFieldsProps = {
  inbox: ConfigField<ConfigResponse['config']['paths']['inbox']>
  library: ConfigField<ConfigResponse['config']['paths']['library']>
  libraryOptions: ConfigResponse['library_options']
}

// As duas pastas do fluxo: de onde a mídia sai e para onde ela vai.
export function FolderFields({ inbox, library, libraryOptions }: FolderFieldsProps) {
  return (
    <FieldGroup>
      <PathField
        label="Pasta de entrada"
        description="Onde chega a mídia nova, fora da coleção do digiKam."
        kind="folder"
        field={inbox}
      />
      <PathField
        label="Biblioteca"
        description={
          libraryOptions.length > 1
            ? 'A pasta da coleção do digiKam, com uma subpasta por ano. O banco tem mais de uma raiz de coleção: escolha uma.'
            : 'A pasta da coleção do digiKam, com uma subpasta por ano.'
        }
        kind="folder"
        field={library}
        options={libraryOptions.length > 1 ? libraryOptions : undefined}
      />
    </FieldGroup>
  )
}
