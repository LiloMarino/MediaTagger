import { type ReviewGroup, useSuggestedTags } from '@/shared/api/review'

import { SuggestedTagRow } from './SuggestedTagRow'

// A tag ideal que só este grupo pediu e o digiKam não tem, com as decisões dela.
export function GroupSuggestedTag({ group }: { group: ReviewGroup }) {
  const { data } = useSuggestedTags()
  const suggestion = data?.single.find((item) => item.group_ids.includes(group.id))
  if (!suggestion) return null

  return (
    <div className="flex flex-col gap-1">
      <span className="text-xs font-medium text-muted-foreground">Tag sugerida pelo modelo</span>
      <SuggestedTagRow suggestion={suggestion} />
    </div>
  )
}
