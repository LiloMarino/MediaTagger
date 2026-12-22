import { ChevronDownIcon } from 'lucide-react'

import { catalogConfigured, type ConfigResponse } from '@/shared/api/config'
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

import { EventsBranchFields } from './EventsBranchFields'
import { ModelFields } from './ModelFields'
import { SimilarPhotosField } from './SimilarPhotosField'

type AdvancedSettingsProps = {
  config: ConfigResponse
}

// O que vale para as três abas: o modelo de visão, o ramo dos eventos e as fotos parecidas. Cada campo grava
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
            O servidor e os modelos, o ramo dos eventos e as fotos parecidas.
          </CardDescription>
        </CardHeader>
        <CollapsiblePanel>
          <CardContent className="flex flex-col gap-6">
            {/* Modelos */}
            <ModelFields
              model={config.config.model}
              classification={config.config.classification}
            />
            {/* Fotos parecidas */}
            <SimilarPhotosField similarPhotos={config.config.classification.similar_photos} />
            {/* Ramo dos eventos */}
            <EventsBranchFields
              eventsBranch={config.config.classification.events_branch}
              catalogReady={catalogConfigured(config.config)}
            />
          </CardContent>
        </CollapsiblePanel>
      </Card>
    </Collapsible>
  )
}
