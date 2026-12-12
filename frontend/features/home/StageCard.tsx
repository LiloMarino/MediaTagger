import { Link } from 'react-router'

import { Button } from '@/shared/components/ui/button'
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'
import { formatNumber } from '@/shared/lib/format'

type StageCardProps = {
  title: string
  count: number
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
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        <CardDescription>{description}</CardDescription>
        <CardAction>
          <Button variant="link" nativeButton={false} render={<Link to={to} />}>
            Abrir a tela
          </Button>
        </CardAction>
      </CardHeader>
      <CardContent>
        <p className="font-heading text-3xl font-semibold">{formatNumber(count)}</p>
        {note && <p className="mt-1 text-sm text-muted-foreground">{note}</p>}
      </CardContent>
    </Card>
  )
}
