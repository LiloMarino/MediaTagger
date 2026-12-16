import { XIcon } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'

import { useRuns } from '@/shared/api/history'
import { type JobInfo, useJobs } from '@/shared/api/jobs'
import { Alert, AlertAction, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import { UndoDialog } from '@/shared/components/UndoDialog'

type DiscardNoticeProps = {
  // A tarefa de envio no executor: vale desde a fila até o fim, e só ela diz quando a execução
  // do diário (`subject_id`) existe e terminou.
  queueId: NonNullable<JobInfo['queue_id']>
  onClose: () => void
}

// O aviso do envio para a Lixeira: "enviando" até a tarefa terminar, e depois o resultado com o
// desfazer da execução inteira.
export function DiscardNotice({ queueId, onClose }: DiscardNoticeProps) {
  const { data: overview } = useJobs()
  const { data: runs } = useRuns()
  const [undoing, setUndoing] = useState(false)

  const job =
    overview &&
    [overview.running, ...overview.queued, ...overview.recent].find(
      (candidate) => candidate?.queue_id === queueId,
    )
  const finished = job && job.status !== 'queued' && job.status !== 'running'
  const run = finished ? runs?.find((candidate) => candidate.id === job.subject_id) : undefined

  let title = 'Enviando para a Lixeira'
  let description = 'O andamento está no painel de tarefas, no topo.'
  if (finished) {
    if (run?.undone) {
      title = 'Envio desfeito'
      description =
        'As fotos voltaram à entrada e à Limpeza, sem a sua decisão; a sugestão automática vale de novo.'
    } else if (job.subject_id === null) {
      title = 'Nada foi enviado'
      description = job.error ?? job.stop_reason ?? 'Não havia fotos descartadas para enviar.'
    } else if (job.status === 'done') {
      title = 'Envio concluído'
      description = 'As fotos descartadas estão na Lixeira do app.'
    } else {
      title = 'O envio parou antes de terminar'
      description = job.error ?? job.stop_reason ?? 'Parte das fotos já está na Lixeira do app.'
    }
  }

  return (
    <Alert>
      <AlertTitle>{title}</AlertTitle>
      <AlertDescription>
        {description}
        {run?.can_undo && (
          <Button variant="link" onClick={() => setUndoing(true)}>
            Desfazer
          </Button>
        )}
        {run && (
          <Button variant="link" nativeButton={false} render={<Link to="/history" />}>
            Abrir o Histórico
          </Button>
        )}
      </AlertDescription>
      <AlertAction>
        <Button variant="ghost" size="icon-xs" onClick={onClose}>
          <XIcon aria-hidden />
          <span className="sr-only">Fechar o aviso</span>
        </Button>
      </AlertAction>
      {run && <UndoDialog runId={run.id} open={undoing} onOpenChange={setUndoing} />}
    </Alert>
  )
}
