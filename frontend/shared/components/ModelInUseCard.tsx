import { Link } from 'react-router'

import { useConfig } from '@/shared/api/config'
import { Button } from '@/shared/components/ui/button'
import {
  Card,
  CardAction,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'

// O modelo e o prompt que a próxima chamada vai usar, com o caminho para mudá-los.
export function ModelInUseCard() {
  const { data: config } = useConfig()
  if (!config) return null

  return (
    <Card size="sm">
      <CardHeader>
        <CardTitle>Modelo: {config.config.model.name || 'nenhum'}</CardTitle>
        <CardDescription className="line-clamp-2">
          Prompt: {config.config.model.prompt}
        </CardDescription>
        <CardAction>
          <Button variant="link" nativeButton={false} render={<Link to="/config" />}>
            Mudar na Configuração
          </Button>
        </CardAction>
      </CardHeader>
    </Card>
  )
}
