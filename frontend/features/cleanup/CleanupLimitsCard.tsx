import type { AppConfig } from '@/shared/api/config'
import { numberCodec, TEXT_SAVE_DELAY_MS, useConfigField } from '@/shared/api/configField'
import { ConfigFieldHeader } from '@/shared/components/ConfigFieldHeader'
import { InfoHint } from '@/shared/components/InfoHint'
import { Button } from '@/shared/components/ui/button'
import { Card, CardContent } from '@/shared/components/ui/card'
import { Input } from '@/shared/components/ui/input'
import { Spinner } from '@/shared/components/ui/spinner'

import type { CleanupSummary } from './api'

type CleanupLimitsCardProps = {
  blurLimit: AppConfig['cleanup']['blur_limit']
  minSide: AppConfig['cleanup']['min_side']
  // O resumo com os limites da última marcação; vazio enquanto ele carrega.
  lastMarking: CleanupSummary | undefined
  onRemark: () => void
  // Uma tarefa em curso ou a marcação já pedida.
  remarkDisabled: boolean
  remarking: boolean
}

// Os dois limites da sugestão automática, lado a lado: a nitidez mínima e o lado maior mínimo.
// A mudança vale ao refazer as automáticas, e o botão só aparece quando um limite difere do usado
// na última marcação.
export function CleanupLimitsCard({
  blurLimit,
  minSide,
  lastMarking,
  onRemark,
  remarkDisabled,
  remarking,
}: CleanupLimitsCardProps) {
  const blur = useConfigField('cleanup.blur_limit', blurLimit, numberCodec)
  const side = useConfigField('cleanup.min_side', minSide, numberCodec)

  // Sem limites gravados (banco de antes deles), o botão aparece até a primeira marcação.
  const changed =
    lastMarking !== undefined &&
    (lastMarking.premarked_blur_limit !== blur.draft ||
      lastMarking.premarked_min_side !== side.draft)
  const error = blur.error ?? side.error

  // A marcação lê os limites já gravados: os dois campos terminam de salvar antes.
  const remark = async () => {
    const saved = await Promise.all([blur.flush(), side.flush()])
    if (saved.every(Boolean)) onRemark()
  }

  return (
    <Card size="sm">
      <CardContent className="flex flex-wrap items-center gap-x-6 gap-y-3">
        {/* Nitidez mínima */}
        <div className="flex items-center gap-2">
          <ConfigFieldHeader
            label="Nitidez mínima"
            htmlFor="cleanup-blur-limit"
            status={blur.status}
            hint={
              <InfoHint>
                <p>
                  A nitidez mede quanto o contorno da foto muda de um ponto ao vizinho. O app reduz
                  a foto, realça as bordas (o laplaciano) e calcula a variância do resultado: quanto
                  mais borrada a foto, menos bordas e menor o número.
                </p>
                <p>
                  Como ler: uma foto firme passa de 200; uma tremida fica perto de 20. Abaixo do
                  limite, a foto é sugerida como tremida. Foto com céu liso também dá número baixo,
                  por isso é só uma sugestão.
                </p>
              </InfoHint>
            }
          />
          <Input
            id="cleanup-blur-limit"
            type="number"
            min={0}
            className="w-24"
            value={blur.draft ?? ''}
            aria-invalid={blur.error !== null || undefined}
            onChange={(event) =>
              blur.change(event.target.value === '' ? null : event.target.valueAsNumber, {
                delay: TEXT_SAVE_DELAY_MS,
              })
            }
            onBlur={() => void blur.flush()}
          />
        </div>

        {/* Lado maior mínimo */}
        <div className="flex items-center gap-2">
          <ConfigFieldHeader
            label="Lado maior mínimo"
            htmlFor="cleanup-min-side"
            status={side.status}
            hint={
              <InfoHint>
                <p>
                  Uma foto com o lado maior abaixo disso é sugerida como resolução baixa. O lado
                  maior é o maior dos dois lados da foto, em pixels.
                </p>
                <p>
                  Ex.: uma de 640 × 480 fica abaixo de 800 px; uma do celular, de 4032 × 3024,
                  passa.
                </p>
              </InfoHint>
            }
          />
          <Input
            id="cleanup-min-side"
            type="number"
            min={1}
            className="w-24"
            value={side.draft ?? ''}
            aria-invalid={side.error !== null || undefined}
            onChange={(event) =>
              side.change(event.target.value === '' ? null : event.target.valueAsNumber, {
                delay: TEXT_SAVE_DELAY_MS,
              })
            }
            onBlur={() => void side.flush()}
          />
          <span className="text-sm text-muted-foreground">px</span>
        </div>

        {/* Refazer as automáticas */}
        {changed && (
          <div className="flex flex-col items-start gap-1.5">
            <Button
              variant="outline"
              size="sm"
              disabled={remarkDisabled}
              onClick={() => void remark()}
            >
              {remarking && <Spinner />}
              Refazer as automáticas com os limites novos
            </Button>
            <p className="text-xs text-muted-foreground">
              Refaz só as sugestões automáticas; o que você decidiu fica.
            </p>
          </div>
        )}
        {error && (
          <p className="text-xs text-destructive" role="alert">
            {error}
          </p>
        )}
      </CardContent>
    </Card>
  )
}
