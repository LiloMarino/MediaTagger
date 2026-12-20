import type { ReviewGroup } from '@/shared/api/review'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import { Field, FieldDescription, FieldLabel } from '@/shared/components/ui/field'
import { Input } from '@/shared/components/ui/input'

// Os candidatos que o acervo deu ao modelo, cada um com o motivo.
export function CandidateList({ candidates }: { candidates: ReviewGroup['candidates'] }) {
  if (candidates.length === 0) return null

  return (
    <div className="flex flex-col gap-1">
      <span className="text-xs font-medium text-muted-foreground">
        Candidatos que o acervo deu ao modelo
      </span>
      <ul className="flex flex-col gap-1 text-sm">
        {candidates.map((candidate) => (
          <li key={candidate.tag} className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
            <Badge variant="secondary">{candidate.tag}</Badge>
            <span className="text-muted-foreground">{candidate.reasons.join('; ')}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

// As tags novas que as fotos parecidas acrescentaram ao grupo depois da resposta, cada uma com o motivo.
export function AddedTagList({ addedTags }: { addedTags: ReviewGroup['added_tags'] }) {
  if (addedTags.length === 0) return null

  return (
    <ul className="flex flex-col gap-1 text-sm text-muted-foreground">
      {addedTags.map((added) => (
        <li key={added.tag} className="flex flex-wrap items-center gap-x-1.5 gap-y-0.5">
          <span>Fotos parecidas, depois de</span>
          <Badge variant="secondary">{added.tag}</Badge>
          <span>: {added.reason}</span>
        </li>
      ))}
    </ul>
  )
}

type ComplementFieldProps = {
  group: ReviewGroup
  value: string
  onChange: (value: string) => void
}

// O complemento que o modelo pediu: o nome da filha do tipo, com os palpites dele a um clique.
export function ComplementField({ group, value, onChange }: ComplementFieldProps) {
  return (
    <Field>
      <FieldLabel htmlFor={`complement-${group.key}`}>Complemento de {group.tag}</FieldLabel>
      <div className="flex items-center gap-1.5">
        <span className="text-sm text-muted-foreground">{group.tag}/</span>
        <Input
          id={`complement-${group.key}`}
          value={value}
          placeholder="Nome da tag filha"
          onChange={(event) => onChange(event.target.value)}
        />
      </div>
      <FieldDescription>
        {group.missing ? `Falta saber: ${group.missing}. ` : ''}
        Com o campo vazio, a aprovação leva só o tipo.
      </FieldDescription>
      {group.guesses.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-xs text-muted-foreground">Palpites do modelo:</span>
          {group.guesses.map((guess) => (
            <Button key={guess} size="xs" variant="outline" onClick={() => onChange(guess)}>
              {guess}
            </Button>
          ))}
        </div>
      )}
    </Field>
  )
}

type AlternativeButtonsProps = {
  alternatives: ReviewGroup['alternatives']
  disabled: boolean
  onPick: (tag: string) => void
}

// As outras tags que o modelo considerou: um clique troca a do grupo por elas.
export function AlternativeButtons({ alternatives, disabled, onPick }: AlternativeButtonsProps) {
  if (alternatives.length === 0) return null

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <span className="text-xs text-muted-foreground">Trocar a tag do grupo por:</span>
      {alternatives.map((alternative) => (
        <Button
          key={alternative}
          size="xs"
          variant="outline"
          disabled={disabled}
          onClick={() => onPick(alternative)}
        >
          {alternative}
        </Button>
      ))}
    </div>
  )
}
