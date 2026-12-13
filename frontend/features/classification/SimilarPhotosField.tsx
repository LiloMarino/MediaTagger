import type { AppConfig } from '@/shared/api/config'
import { useConfigField } from '@/shared/api/configField'
import { ConfigFieldHeader } from '@/shared/components/ConfigFieldHeader'
import { InfoHint } from '@/shared/components/InfoHint'
import { Checkbox } from '@/shared/components/ui/checkbox'
import { Field, FieldDescription } from '@/shared/components/ui/field'

type SimilarPhotosFieldProps = {
  similarPhotos: AppConfig['classification']['similar_photos']
}

// Liga ou desliga as fotos parecidas, que valem para o lote e para a medição de acerto.
export function SimilarPhotosField({ similarPhotos }: SimilarPhotosFieldProps) {
  const field = useConfigField('classification.similar_photos', similarPhotos)

  return (
    <Field orientation="horizontal">
      <Checkbox
        id="similar-photos"
        checked={field.draft}
        onCheckedChange={(checked) => field.change(checked)}
      />
      <div className="flex flex-col gap-1">
        <ConfigFieldHeader
          label="Usar fotos parecidas"
          htmlFor="similar-photos"
          status={field.status}
          hint={
            <InfoHint>
              <p>
                O app compara cada grupo com as fotos da Biblioteca que já têm tag e entrega ao
                modelo as tags dessas fotos parecidas, com a parcela de cada uma. Exemplo: 7 de 10
                fotos parecidas têm Evento/Natal.
              </p>
              <p>
                A comparação usa um modelo de imagem que roda no computador e é baixado uma vez. Sem
                ele, o lote segue sem esse sinal.
              </p>
            </InfoHint>
          }
        />
        <FieldDescription>
          Ajuda o modelo a escolher a tag. Baixa uma vez um modelo de uns 350 MB.
        </FieldDescription>
        {field.error && <FieldDescription>{field.error}</FieldDescription>}
      </div>
    </Field>
  )
}
