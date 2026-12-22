import { type EventsBranchInfo, useEventsBranch } from '@/shared/api/classification'
import type { AppConfig } from '@/shared/api/config'
import { type ConfigField, useConfigField } from '@/shared/api/configField'
import { EventsBranchField } from '@/shared/components/EventsBranchField'
import { InfoHint } from '@/shared/components/InfoHint'
import { Skeleton } from '@/shared/components/ui/skeleton'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/shared/components/ui/table'
import { formatCount } from '@/shared/lib/format'

import { SetupStepFrame } from './SetupStepFrame'

type EventsStepProps = {
  eventsBranch: AppConfig['classification']['events_branch']
  // O modo já tem de onde ler as tags (o banco do digiKam, ou a Biblioteca sem ele).
  catalogReady: boolean
  mode: AppConfig['library']['mode']
}

const PER_DAY = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 1 })

// O passo do ramo da árvore do digiKam (ou da lista de tags) onde ficam os eventos. O calendário do lote usa as tags
// dele para dizer ao modelo quais eventos aconteceram perto do dia das fotos em outros anos.
export function EventsStep({ eventsBranch, catalogReady, mode }: EventsStepProps) {
  const field = useConfigField('classification.events_branch', eventsBranch)
  const info = useEventsBranch(catalogReady)

  // Avançar grava o ramo que a tela mostra, também o deduzido das fotos.
  async function save() {
    if (!info.data?.effective) return true
    field.change(field.draft ?? info.data.effective)
    return field.flush()
  }

  return (
    <SetupStepFrame
      step="events"
      title="Os eventos"
      description="O modelo classifica as mídias em grupos pelo horário e consulta o calendário de eventos de outros anos. O MediaTagger precisa saber qual ramo da sua árvore guarda os eventos."
      onAdvance={save}
    >
      {!catalogReady && (
        <p className="text-sm text-muted-foreground">
          {mode === 'digikam'
            ? 'Escolha o banco do digiKam no passo anterior: o ramo dos eventos é deduzido das tags dele.'
            : 'Escolha a Biblioteca no passo anterior: o ramo dos eventos é deduzido das tags das fotos dela.'}
        </p>
      )}
      {info.error && <p className="text-sm text-muted-foreground">{info.error.message}</p>}
      {catalogReady && !info.data && !info.error && <Skeleton className="h-40 w-full" />}
      {info.data && <EventsBranchChoice info={info.data} field={field} />}
    </SetupStepFrame>
  )
}

function EventsBranchChoice({
  info,
  field,
}: {
  info: EventsBranchInfo
  field: ConfigField<string | null>
}) {
  return (
    <>
      {/* O que as fotos indicam */}
      {info.deduced ? (
        <p className="text-sm">
          Pelas suas fotos, os eventos ficam em <strong>{info.deduced}</strong>: as mídias dessas
          tags se concentram em poucos dias, como numa festa ou numa viagem.
        </p>
      ) : (
        <p className="text-sm text-muted-foreground">
          Nenhum ramo da árvore parece guardar eventos (é preciso ao menos duas tags com mídia
          datada). Escolha um abaixo ou deixe em branco: o lote funciona sem o calendário.
        </p>
      )}

      {/* Candidatos */}
      {info.candidates.length > 0 && (
        <div className="flex flex-col gap-2">
          <p className="flex items-center gap-1.5 text-sm font-medium">
            Ramos candidatos
            <InfoHint>
              <p>
                A pontuação é a média de mídias por dia em cada tag do ramo: quantas mídias da tag
                foram feitas, em média, no mesmo dia.
              </p>
              <p>
                Exemplo: uma tag com 30 mídias em 2 dias dá 15 por dia, e uma tag com 30 mídias em
                30 dias dá 1 por dia. Pontuação alta indica tags de evento; perto de 1 indica
                assunto espalhado no tempo, como Comida ou Paisagem.
              </p>
            </InfoHint>
          </p>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Ramo</TableHead>
                <TableHead className="text-right">Tags com mídia</TableHead>
                <TableHead className="text-right">Mídias</TableHead>
                <TableHead className="text-right">Mídias por dia</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {info.candidates.map((candidate) => (
                <TableRow key={candidate.branch}>
                  <TableCell>{candidate.branch}</TableCell>
                  <TableCell className="text-right">
                    {formatCount(candidate.tags, 'tag', 'tags')}
                  </TableCell>
                  <TableCell className="text-right">
                    {formatCount(candidate.media, 'mídia', 'mídias')}
                  </TableCell>
                  <TableCell className="text-right">
                    {PER_DAY.format(candidate.media_per_day)}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}

      {/* Escolha */}
      <EventsBranchField id="events-branch" info={info} field={field} />
    </>
  )
}
