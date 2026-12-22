import { inTagTree, useLibraryMode } from '@/shared/api/config'
import { useSuggestedTags } from '@/shared/api/review'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'

import { SuggestedTagRow } from './SuggestedTagRow'

// As tags que o modelo quis dar a 2 ou mais grupos e que o digiKam ainda não tem.
export function SuggestedTagsCard() {
  const { data } = useSuggestedTags()
  const mode = useLibraryMode()
  if (!data || data.shared.length === 0) return null

  return (
    <Card>
      <CardHeader>
        <CardTitle>Tags sugeridas</CardTitle>
        <CardDescription>
          O modelo quis estas tags em mais de um grupo e nenhuma delas está {inTagTree(mode)}. Uma
          decisão vale para todos os grupos que a pediram.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {data.shared.map((suggestion) => (
          <SuggestedTagRow key={suggestion.key} suggestion={suggestion} />
        ))}
      </CardContent>
    </Card>
  )
}
