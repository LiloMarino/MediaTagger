import type { ReviewGroup } from '@/shared/api/review'
import { Badge } from '@/shared/components/ui/badge'

import { suggestedPath } from './labels'

// A tag que o grupo sugere: a do acervo em destaque; a que o digiKam ainda não tem, tracejada; sem
// tag, a marca "Sem tag".
export function GroupSuggestion({ group }: { group: ReviewGroup }) {
  if (group.outcome === 'failure') return <Badge variant="destructive">Falha</Badge>
  const path = suggestedPath(group)
  if (path === null) return <Badge variant="outline">Sem tag</Badge>
  return (
    <Badge
      variant={group.outcome === 'new' ? 'suggested' : 'secondary'}
      className="max-w-full"
      title={path}
    >
      <span className="truncate">{group.outcome === 'new' ? `Tag nova: ${path}` : path}</span>
    </Badge>
  )
}
