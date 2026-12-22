import type { LibraryMode } from '@/shared/api/config'
import type { ReviewGroup, ReviewSituation } from '@/shared/api/review'
import { formatDateTimeShort, formatDay } from '@/shared/lib/format'

// A situação de cada aba, na ordem em que aparecem. Um grupo está em uma só.
export const SITUATION_LABELS: Record<ReviewSituation, string> = {
  similar: 'Fotos parecidas',
  model: 'Modelo',
  attention: 'Precisa de atenção',
  suggested: 'Tags sugeridas',
  decided: 'Decididos',
}

export const SITUATIONS = Object.keys(SITUATION_LABELS) as ReviewSituation[]

// O que a aba explica sobre os grupos dela.
export const SITUATION_NOTES: Record<ReviewSituation, string> = {
  similar:
    'Grupos sem resposta do modelo: a tag vem das fotos parecidas da Biblioteca. Contam grupos, não fotos.',
  model: 'Grupos em que o modelo de visão, ou o modelo maior, escolheu a tag.',
  attention:
    'Grupos em que o modelo tem pouca confiança ou em que as fotos parecidas do acervo apontam para outra tag.',
  suggested:
    'Grupos cuja tag ideal o digiKam ainda não tem. Uma decisão sobre a tag vale para todos os grupos que a pediram.',
  decided: 'Grupos sem mídia a revisar. Desfazer devolve o grupo para a aba dele.',
}

// Sem o digiKam, a tag ideal falta na lista de tags do app, não na árvore do digiKam.
export function situationNote(situation: ReviewSituation, mode: LibraryMode) {
  if (situation === 'suggested' && mode !== 'digikam')
    return 'Grupos cuja tag ideal a lista de tags ainda não tem. Uma decisão sobre a tag vale para todos os grupos que a pediram.'
  return SITUATION_NOTES[situation]
}

export const SITUATION_EMPTY: Record<ReviewSituation, string> = {
  similar: 'Nenhum grupo vindo das fotos parecidas.',
  model: 'Nenhum grupo do modelo a revisar.',
  attention: 'Nenhum grupo pede atenção agora.',
  suggested: 'Nenhum grupo com tag sugerida.',
  decided: 'Nenhum grupo decidido ainda.',
}

// A aba que o endereço pede; qualquer outra coisa abre "Modelo".
export function parseSituation(value: string | null): ReviewSituation {
  return SITUATIONS.find((situation) => situation === value) ?? 'model'
}

export type ReviewView = 'date' | 'tag'

export const VIEW_LABELS: Record<ReviewView, string> = {
  date: 'Por data',
  tag: 'Por tag',
}

export const VIEWS = Object.keys(VIEW_LABELS) as ReviewView[]

// A visão que o endereço pede; qualquer outra coisa abre "Por data".
export function parseView(value: string | null): ReviewView {
  return VIEWS.find((view) => view === value) ?? 'date'
}

const TIME = new Intl.DateTimeFormat('pt-BR', { timeStyle: 'short' })

// "10/12/2026 14:00 – 16:30": o fim sem a data quando é no mesmo dia.
export function formatSpan(group: ReviewGroup) {
  if (!group.starts_at) return 'Sem data'
  const start = new Date(group.starts_at)
  if (!group.ends_at) return formatDateTimeShort(group.starts_at)
  const end = new Date(group.ends_at)
  return start.toDateString() === end.toDateString()
    ? `${formatDateTimeShort(group.starts_at)} – ${TIME.format(end)}`
    : `${formatDateTimeShort(group.starts_at)} – ${formatDateTimeShort(group.ends_at)}`
}

// O motivo da tag que as fotos parecidas deram ao grupo, com a contagem do voto.
export function similarReason(group: ReviewGroup) {
  return group.candidates.find((candidate) => candidate.tag === group.tag)?.reasons[0]
}

// O caminho da tag que o grupo sugere: a do acervo ou a nova; sem tag, `null`.
export function suggestedPath(group: ReviewGroup) {
  if (group.outcome === 'tag') return group.tag
  if (group.outcome === 'new' && group.new_tag)
    return `${group.new_tag.branch}/${group.new_tag.name}`
  return null
}

// O grupo tem mídia que ainda espera uma decisão.
export function hasOpenMedia(group: ReviewGroup) {
  return group.to_review + group.edited > 0
}

// Num grupo de tag nova, aceitar mídia a revisar pede o nome da filha.
export function needsName(group: ReviewGroup) {
  return group.outcome === 'new' && group.to_review > 0
}

// Num grupo que pede complemento, aceitar mídia a revisar leva o nome da filha do tipo.
export function asksComplement(group: ReviewGroup) {
  return group.kind === 'needs_complement' && group.tag !== null && group.to_review > 0
}

// Trocar a tag do grupo por uma alternativa vale enquanto o modelo deu tag e há mídia a decidir.
export function canPickAlternative(group: ReviewGroup) {
  return group.outcome === 'tag' && hasOpenMedia(group) && group.alternatives.length > 0
}

// As alternativas que têm tecla: 1, 2 e 3.
export const ALTERNATIVE_KEYS = 3

// Quantas mídias o grupo tem em cada estado: "6 mídias: 2 a revisar, 1 aprovada".
export function formatCounts(group: ReviewGroup) {
  const parts = [
    group.to_review > 0 && `${group.to_review} a revisar`,
    group.edited > 0 && `${group.edited} ${group.edited === 1 ? 'editada' : 'editadas'}`,
    group.approved > 0 && `${group.approved} ${group.approved === 1 ? 'aprovada' : 'aprovadas'}`,
  ].filter(Boolean)
  return `${group.total} ${group.total === 1 ? 'mídia' : 'mídias'}: ${parts.join(', ')}`
}

export type GroupSection = { key: string; title: string; groups: ReviewGroup[] }

const NO_DATE = 'Sem data'
const NO_TAG = 'Sem tag'

// Reúne os grupos em seções: por dia do início (sem data por último) ou pela tag sugerida (sem tag
// por último); dentro de cada seção, os grupos seguem a ordem do tempo.
export function groupSections(groups: ReviewGroup[], view: ReviewView): GroupSection[] {
  const sections = new Map<string, GroupSection>()
  for (const group of groups) {
    const key =
      view === 'date'
        ? (group.starts_at?.slice(0, 10) ?? NO_DATE)
        : (suggestedPath(group) ?? NO_TAG)
    const title = view === 'date' && key !== NO_DATE ? formatDay(key) : key
    const section = sections.get(key) ?? { key, title, groups: [] }
    section.groups.push(group)
    sections.set(key, section)
  }
  const last = view === 'date' ? NO_DATE : NO_TAG
  return [...sections.values()].sort((a, b) => {
    if (a.key === last) return 1
    if (b.key === last) return -1
    return a.key.localeCompare(b.key)
  })
}
