import type { ConfigResponse } from '@/shared/api/config'
import { numberCodec, useConfigField } from '@/shared/api/configField'
import { useLibraryTags } from '@/shared/api/library'
import { ConfigFieldHeader } from '@/shared/components/ConfigFieldHeader'
import { ConfigNumberField } from '@/shared/components/ConfigNumberField'
import { InfoHint } from '@/shared/components/InfoHint'
import { Combobox } from '@/shared/components/ui/combobox'
import { Field, FieldDescription, FieldGroup } from '@/shared/components/ui/field'

type EventFieldsProps = {
  events: ConfigResponse['config']['events']
  digikamDatabase: ConfigResponse['config']['digikam']['database']
}

// Como as fotos seguidas no tempo viram um evento, e onde ficam os tipos de evento.
export function EventFields({ events, digikamDatabase }: EventFieldsProps) {
  const branch = useConfigField('events.branch', events.branch)
  const gapHours = useConfigField('events.gap_hours', events.gap_hours, numberCodec)
  const minPhotos = useConfigField('events.min_photos', events.min_photos, numberCodec)

  // Só as tags com filhos servem de ramo de eventos: os filhos são os tipos.
  const hasDatabase = digikamDatabase !== ''
  const libraryTags = useLibraryTags(hasDatabase)
  const branchOptions = (libraryTags.data ?? [])
    .filter((tag) => tag.has_children)
    .map((tag) => tag.path)

  return (
    <FieldGroup>
      <Field>
        <ConfigFieldHeader
          label="Ramo dos eventos"
          htmlFor="events-branch"
          status={branch.status}
          hint={
            <InfoHint>
              <p>
                É a tag do digiKam cujos filhos são os tipos de evento que já existem. Com o ramo
                Evento e os filhos Natal e Aniversário, o modelo escolhe entre Natal, Aniversário ou
                propõe um tipo novo.
              </p>
              <p>Sem ramo escolhido, a etapa de eventos não roda.</p>
            </InfoHint>
          }
        />
        <Combobox
          id="events-branch"
          items={branchOptions}
          value={branch.draft}
          onValueChange={(chosen) => branch.change(chosen)}
          placeholder="Busque uma tag"
          emptyText="Nenhuma tag com filhos encontrada."
          disabled={!hasDatabase || libraryTags.isError}
        />
        {!hasDatabase ? (
          <FieldDescription>
            Escolha o banco do digiKam, na Configuração, para listar as tags.
          </FieldDescription>
        ) : libraryTags.isError ? (
          <FieldDescription>{libraryTags.error.message}</FieldDescription>
        ) : (
          <FieldDescription>
            Só aparecem as tags que têm filhos. Os filhos do ramo são os tipos de evento.
          </FieldDescription>
        )}
      </Field>

      <ConfigNumberField
        id="events-gap-hours"
        label="Intervalo entre eventos (horas)"
        step="any"
        hint={
          <InfoHint>
            <p>
              Duas fotos seguidas no tempo ficam no mesmo evento se o intervalo entre elas for de
              até este tanto de horas; um intervalo maior abre outro evento.
            </p>
            <p>
              Com 3 horas, fotos às 19h, 20h e 22h30 são um evento só (a maior pausa é de 2h30); a
              próxima, à 1h30 do dia seguinte, abre outro evento.
            </p>
          </InfoHint>
        }
        field={gapHours}
      />

      <ConfigNumberField
        id="events-min-photos"
        label="Mínimo de fotos por evento"
        hint={
          <InfoHint>
            <p>
              Um grupo de fotos seguidas só vira evento se tiver pelo menos este tanto de fotos; com
              menos, as fotos ficam avulsas, sem pergunta ao modelo.
            </p>
            <p>Com 5, um grupo de 4 fotos fica avulso e um de 5 vira evento.</p>
          </InfoHint>
        }
        field={minPhotos}
      />
    </FieldGroup>
  )
}
