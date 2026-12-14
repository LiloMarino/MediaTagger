import { useEffect, useEffectEvent, useState } from 'react'

// A distância antes do fim da lista em que a próxima página já é pedida.
const LOOK_AHEAD = '400px'

// Chama `onVisible` quando o elemento marcado com a ref devolvida (o sentinela no fim de uma
// lista) entra na área visível. Com `enabled` ligado, o sentinela é observado de novo a cada
// ativação: se ele ainda está à vista depois de uma página carregar, o pedido sai outra vez.
export function useSentinel(onVisible: () => void, enabled: boolean) {
  const [element, setElement] = useState<Element | null>(null)
  const handleVisible = useEffectEvent(onVisible)

  useEffect(() => {
    if (!element || !enabled) return
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) handleVisible()
      },
      { rootMargin: LOOK_AHEAD },
    )
    observer.observe(element)
    return () => observer.disconnect()
  }, [element, enabled])

  return setElement
}
