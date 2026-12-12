import { ChevronDownIcon } from 'lucide-react'

import type { ConfigResponse } from '@/shared/api/config'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'
import {
  Collapsible,
  CollapsiblePanel,
  CollapsibleTrigger,
} from '@/shared/components/ui/collapsible'

import { EventFields } from './EventFields'
import { ModelFields } from './ModelFields'

type AdvancedSettingsProps = {
  config: ConfigResponse
}

// O que vale para as três abas: o modelo de visão e o agrupamento em eventos. Cada campo grava
// ao mudar.
export function AdvancedSettings({ config }: AdvancedSettingsProps) {
  return (
    <Collapsible>
      <Card size="sm">
        <CardHeader>
          <CollapsibleTrigger>
            <CardTitle>Avançado</CardTitle>
            <ChevronDownIcon className="ml-auto size-4 text-muted-foreground transition-transform group-data-panel-open/collapsible-trigger:rotate-180" />
          </CollapsibleTrigger>
          <CardDescription>
            O servidor, o modelo e o prompt, e como as fotos viram eventos.
          </CardDescription>
        </CardHeader>
        <CollapsiblePanel>
          <CardContent className="flex flex-col gap-6">
            {/* Modelo de visão */}
            <ModelFields model={config.config.model} defaultPrompt={config.default_prompt} />
            {/* Eventos */}
            <EventFields
              events={config.config.events}
              digikamDatabase={config.config.digikam.database}
            />
          </CardContent>
        </CollapsiblePanel>
      </Card>
    </Collapsible>
  )
}
