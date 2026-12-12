import type { AppConfig } from '@/shared/api/config'
import { numberCodec, TEXT_SAVE_DELAY_MS, useConfigField } from '@/shared/api/configField'
import { ConfigFieldHeader } from '@/shared/components/ConfigFieldHeader'
import { InfoHint } from '@/shared/components/InfoHint'
import { Button } from '@/shared/components/ui/button'
import { Card, CardContent } from '@/shared/components/ui/card'
import { Input } from '@/shared/components/ui/input'
import { Spinner } from '@/shared/components/ui/spinner'

const PHASH_BITS = 64

type ToleranceCardProps = {
  phashLimit: AppConfig['duplicates']['phash_limit']
  onSearch: () => void
  // Uma busca já pedida ou outra tarefa em curso.
  searchDisabled: boolean
  searching: boolean
}

// A semelhança que a tolerância em bits equivale: 100 * (1 - bits / 64), a mesma conta da
// porcentagem de cada cópia.
function toleranceLabel(bits: number | null) {
  if (bits === null || !Number.isFinite(bits) || bits < 0 || bits > PHASH_BITS) return null
  if (bits === 0) return 'só a impressão digital idêntica'
  return `≈ ${Math.min(99, Math.round(100 * (1 - bits / PHASH_BITS)))}% de semelhança`
}

// O quanto duas fotos podem diferir para contarem como duplicatas, numa linha só; a mudança vale
// ao buscar de novo.
export function ToleranceCard({
  phashLimit,
  onSearch,
  searchDisabled,
  searching,
}: ToleranceCardProps) {
  const field = useConfigField('duplicates.phash_limit', phashLimit, numberCodec)
  const equivalent = toleranceLabel(field.draft)

  return (
    <Card size="sm">
      <CardContent className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <ConfigFieldHeader
          label="Tolerância (bits)"
          htmlFor="duplicates-phash-limit"
          status={field.status}
          hint={
            <InfoHint>
              <p>
                Cada foto ganha uma impressão digital de 64 bits que resume o desenho dela. Este
                número, de 0 a 64, é quantos desses bits podem diferir para duas fotos contarem como
                a mesma imagem, contra a Biblioteca ou dentro da entrada. A porcentagem ao lado é a
                mesma conta da semelhança de cada cópia: 4 bits dão cerca de 94%.
              </p>
              <p>
                Como ler, numa calibração com 6 fotos sintéticas: a mesma foto recomprimida ou
                reduzida dá de 0 a 2 bits; duas fotos seguidas da mesma cena, de 6 a 14; fotos
                diferentes, de 28 a 38 (perto de 32 é o acaso).
              </p>
              <p>
                Esse número só aponta os candidatos: cada par apontado é conferido pedaço a pedaço
                nas miniaturas, e só vira duplicata se passar. Subir aponta mais candidatos; descer
                deixa escapar a cópia muito alterada; em 0, só conta a impressão digital idêntica.
              </p>
              <p>A mudança vale quando você busca de novo, sem reler nenhuma foto.</p>
            </InfoHint>
          }
        />
        <Input
          id="duplicates-phash-limit"
          type="number"
          min={0}
          max={PHASH_BITS}
          className="w-20"
          value={field.draft ?? ''}
          aria-invalid={field.error !== null || undefined}
          onChange={(event) =>
            field.change(event.target.value === '' ? null : event.target.valueAsNumber, {
              delay: TEXT_SAVE_DELAY_MS,
            })
          }
          onBlur={() => void field.flush()}
        />
        <span className="text-sm text-muted-foreground">{field.error ?? equivalent}</span>
        <Button size="sm" disabled={searchDisabled} onClick={onSearch}>
          {searching && <Spinner />}
          Buscar de novo
        </Button>
      </CardContent>
    </Card>
  )
}
