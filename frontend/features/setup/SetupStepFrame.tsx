import { useQueryClient } from '@tanstack/react-query'
import { type ReactNode, useState } from 'react'
import { Link, useNavigate } from 'react-router'

import { savedLibraryMode, useLibraryMode } from '@/shared/api/config'
import { Button } from '@/shared/components/ui/button'
import { Card, CardContent } from '@/shared/components/ui/card'
import { Spinner } from '@/shared/components/ui/spinner'
import { cn } from '@/shared/lib/utils'

import { type SetupStepPath, setupSteps } from './steps'

type SetupStepFrameProps = {
  step: SetupStepPath
  title: string
  description: string
  // O que impede de avançar, em uma frase; sem ele o botão fica liberado.
  blockedReason?: string | null
  // Grava o que o passo ainda não gravou; o avanço só segue quando devolve verdadeiro.
  onAdvance?: () => Promise<boolean>
  children: ReactNode
}

// A moldura de um passo: onde se está, o título, o conteúdo e o voltar e avançar. O último passo
// conclui e abre o Início.
export function SetupStepFrame({
  step,
  title,
  description,
  blockedReason,
  onAdvance,
  children,
}: SetupStepFrameProps) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [advancing, setAdvancing] = useState(false)
  const steps = setupSteps(useLibraryMode())
  const index = steps.findIndex((item) => item.path === step)
  const previous = steps[index - 1]
  const isLast = index === steps.length - 1

  async function advance() {
    setAdvancing(true)
    const saved = onAdvance ? await onAdvance() : true
    setAdvancing(false)
    if (!saved) return
    // O próximo passo depende do modo, que este passo pode ter acabado de gravar: ele sai da
    // configuração já salva.
    const savedSteps = setupSteps(savedLibraryMode(queryClient))
    const next = savedSteps[savedSteps.findIndex((item) => item.path === step) + 1]
    if (next) void navigate(`/setup/${next.path}`)
    else void navigate('/', { state: { setupDone: true } })
  }

  return (
    <div className="flex flex-col gap-6">
      {/* Onde se está */}
      <nav aria-label="Passos do assistente">
        <ol
          className="grid gap-2"
          style={{ gridTemplateColumns: `repeat(${steps.length}, minmax(0, 1fr))` }}
        >
          {steps.map((item, position) => (
            <li
              key={item.path}
              aria-current={position === index ? 'step' : undefined}
              className="flex flex-col gap-1.5"
            >
              <span
                className={cn(
                  'h-1 rounded-full bg-border',
                  position < index && 'bg-foreground',
                  position === index && 'bg-selection',
                )}
              />
              <span
                className={cn(
                  'text-xs',
                  position === index ? 'font-medium text-foreground' : 'text-muted-foreground',
                )}
              >
                {position + 1}. {item.label}
              </span>
            </li>
          ))}
        </ol>
      </nav>

      {/* Título */}
      <div className="flex flex-col gap-1">
        <p className="text-xs font-medium text-muted-foreground">
          Passo {index + 1} de {steps.length}
        </p>
        <h1 className="font-heading text-xl font-semibold">{title}</h1>
        <p className="text-sm text-muted-foreground">{description}</p>
      </div>

      {/* Conteúdo do passo */}
      <Card>
        <CardContent className="flex flex-col gap-4">{children}</CardContent>
      </Card>

      {/* Voltar e avançar */}
      <div className="flex items-center justify-between gap-4">
        {previous ? (
          <Button
            variant="outline"
            nativeButton={false}
            render={<Link to={`/setup/${previous.path}`} />}
          >
            Voltar
          </Button>
        ) : (
          <span />
        )}
        <div className="flex items-center gap-3">
          {blockedReason && <p className="text-sm text-muted-foreground">{blockedReason}</p>}
          <Button disabled={Boolean(blockedReason) || advancing} onClick={() => void advance()}>
            {advancing && <Spinner />}
            {isLast ? 'Concluir' : 'Avançar'}
          </Button>
        </div>
      </div>
    </div>
  )
}
