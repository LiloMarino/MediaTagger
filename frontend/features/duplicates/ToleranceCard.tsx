import type { AppConfig } from '@/shared/api/config'
import { numberCodec, useConfigField } from '@/shared/api/configField'
import { ConfigNumberField } from '@/shared/components/ConfigNumberField'
import { InfoHint } from '@/shared/components/InfoHint'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'

type ToleranceCardProps = {
  phashLimit: AppConfig['duplicates']['phash_limit']
}

// O quanto duas fotos podem diferir para a Entrada marcar a segunda como duplicata.
export function ToleranceCard({ phashLimit }: ToleranceCardProps) {
  const field = useConfigField('duplicates.phash_limit', phashLimit, numberCodec)

  return (
    <Card>
      <CardHeader>
        <CardTitle>Tolerância</CardTitle>
        <CardDescription>
          Como a Entrada reconhece a mesma foto recomprimida ou reduzida. A mudança vale na próxima
          vez que a Entrada inventariar.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <ConfigNumberField
          id="duplicates-phash-limit"
          label="Diferença máxima entre fotos parecidas (bits)"
          hint={
            <InfoHint>
              <p>
                Cada foto ganha uma impressão digital de 64 bits que resume o desenho dela. Este
                número é quantos desses 64 bits podem diferir para duas fotos contarem como a mesma
                imagem.
              </p>
              <p>
                Como ler, numa calibração com 6 fotos sintéticas: a mesma foto recomprimida ou
                reduzida dá de 0 a 2; duas fotos seguidas da mesma cena, de 6 a 14; fotos
                diferentes, de 28 a 38 (perto de 32 é o acaso).
              </p>
              <p>
                Esse número só aponta os candidatos: cada par apontado é conferido pedaço a pedaço
                nas miniaturas, e só vira duplicata se passar. Duas fotos seguidas da mesma cena
                (rajada) não contam como duplicata.
              </p>
              <p>
                Subir aponta mais candidatos para a conferência. Descer deixa escapar a cópia muito
                alterada. Em 0, só conta a impressão digital idêntica.
              </p>
            </InfoHint>
          }
          description="De 0 a 64. Duas fotos cujas impressões digitais diferem em até esse número de bits contam como a mesma imagem, contra a Biblioteca ou dentro da entrada."
          field={field}
        />
      </CardContent>
    </Card>
  )
}
