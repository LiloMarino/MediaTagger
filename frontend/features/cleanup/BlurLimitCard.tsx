import type { AppConfig } from '@/shared/api/config'
import { numberCodec, TEXT_SAVE_DELAY_MS, useConfigField } from '@/shared/api/configField'
import { ConfigFieldHeader } from '@/shared/components/ConfigFieldHeader'
import { InfoHint } from '@/shared/components/InfoHint'
import { Button } from '@/shared/components/ui/button'
import { Card, CardContent } from '@/shared/components/ui/card'
import { Input } from '@/shared/components/ui/input'
import { Spinner } from '@/shared/components/ui/spinner'

type BlurLimitCardProps = {
  blurLimit: AppConfig['cleanup']['blur_limit']
  onRemark: () => void
  // Uma tarefa em curso ou a marcação já pedida.
  remarkDisabled: boolean
  remarking: boolean
}

// O quanto a foto precisa ser nítida para não ser sugerida como tremida, numa linha só; a
// mudança vale ao marcar de novo.
export function BlurLimitCard({
  blurLimit,
  onRemark,
  remarkDisabled,
  remarking,
}: BlurLimitCardProps) {
  const field = useConfigField('cleanup.blur_limit', blurLimit, numberCodec)

  // A marcação lê o limite já gravado: o campo termina de salvar antes.
  const remark = async () => {
    if (await field.flush()) onRemark()
  }

  return (
    <Card size="sm">
      <CardContent className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <ConfigFieldHeader
          label="Limite de nitidez"
          htmlFor="cleanup-blur-limit"
          status={field.status}
          hint={
            <InfoHint>
              <p>
                A nitidez mede quantas bordas a foto tem. O app reduz a foto, passa um filtro que
                realça as bordas (o laplaciano) e calcula a variância do resultado: quanto mais
                borrada ou tremida a foto, menos bordas e menor o número. Foto com céu liso também
                dá número baixo, por isso é só uma sugestão.
              </p>
              <p>
                Como ler, numa calibração com fotos sintéticas e a mesma cena borrada em graus
                diferentes: nítida, de 310 a 556; levemente borrada, de 177 a 304; moderada, de 70 a
                111; forte, de 25 a 35; muito forte, de 10 a 17. O limite de 50 marca a tremida
                forte e deixa passar a nítida e a levemente borrada.
              </p>
              <p>
                Subir o limite marca mais fotos como tremidas; descer marca menos. A mudança vale
                quando você pede para marcar de novo, sem reler nenhuma foto, e a sua decisão em
                cada foto não muda.
              </p>
            </InfoHint>
          }
        />
        <Input
          id="cleanup-blur-limit"
          type="number"
          min={0}
          className="w-24"
          value={field.draft ?? ''}
          aria-invalid={field.error !== null || undefined}
          onChange={(event) =>
            field.change(event.target.value === '' ? null : event.target.valueAsNumber, {
              delay: TEXT_SAVE_DELAY_MS,
            })
          }
          onBlur={() => void field.flush()}
        />
        <span className="text-sm text-muted-foreground">
          {field.error ?? 'abaixo disso a foto é sugerida como tremida'}
        </span>
        <Button size="sm" disabled={remarkDisabled} onClick={() => void remark()}>
          {remarking && <Spinner />}
          Marcar de novo
        </Button>
      </CardContent>
    </Card>
  )
}
