import { Link } from 'react-router'

import { Button } from '@/shared/components/ui/button'
import { Card, CardContent } from '@/shared/components/ui/card'
import { formatNumber } from '@/shared/lib/format'

type StageCardProps = {
  title: string
  // Vazio quando a etapa ainda não tem contagem.
  count: number | null
  // De que a contagem é feita.
  description: string
  // Uma linha à parte, para o que a contagem deixou de fora.
  note?: string
  // A tela da etapa.
  to: string
}

// Uma etapa do fluxo: quantas mídias estão nela e o caminho para a tela dela.
export function StageCard({ title, count, description, note, to }: StageCardProps) {
  return (
    <Card size="sm">
      <CardContent className="flex items-center gap-4">
        {/* Contagem */}
        <p className="w-16 shrink-0 text-right font-heading text-xl font-semibold">
          {count === null ? '—' : formatNumber(count)}
        </p>

        {/* Etapa */}
        <div className="flex min-w-0 flex-1 flex-col gap-0.5">
          <p className="font-heading text-sm font-medium">{title}</p>
          <p className="text-muted-foreground">{description}</p>
          {note && <p className="text-muted-foreground">{note}</p>}
        </div>

        <Button variant="outline" size="sm" nativeButton={false} render={<Link to={to} />}>
          Abrir a tela
        </Button>
      </CardContent>
    </Card>
  )
}
