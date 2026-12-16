'use client'

import { Slider as SliderPrimitive } from '@base-ui/react/slider'
import { cn } from 'cn'

type SliderProps = Omit<SliderPrimitive.Root.Props<readonly number[]>, 'value' | 'defaultValue'> & {
  // Uma alça por valor: dois valores dão o intervalo entre as alças.
  value?: readonly number[]
  defaultValue?: readonly number[]
  // O nome de cada alça para o leitor de tela.
  getAriaLabel?: (index: number) => string
  // O valor de cada alça como é falado ("94%"), no lugar do número cru.
  getAriaValueText?: (value: number, index: number) => string
  // O par de valores de uma faixa anterior, marcada tracejada em volta da trilha para ser
  // comparada com a faixa de agora; fica atrás das alças.
  previousRange?: readonly [number, number]
}

// A posição de `value` ao longo da trilha, em porcentagem.
function percentOf(value: number, min: number, max: number) {
  return ((value - min) / (max - min)) * 100
}

function Slider({
  className,
  defaultValue,
  value,
  min = 0,
  max = 100,
  getAriaLabel,
  getAriaValueText,
  previousRange,
  ...props
}: SliderProps) {
  const thumbCount = (value ?? defaultValue ?? [min]).length

  return (
    <SliderPrimitive.Root
      data-slot="slider"
      className={cn('data-horizontal:w-full', className)}
      defaultValue={defaultValue}
      value={value}
      min={min}
      max={max}
      {...props}
    >
      <SliderPrimitive.Control className="relative flex h-5 w-full touch-none items-center select-none data-disabled:opacity-50">
        <SliderPrimitive.Track
          data-slot="slider-track"
          className="relative h-1 w-full grow overflow-hidden rounded-full bg-muted select-none"
        >
          <SliderPrimitive.Indicator
            data-slot="slider-range"
            className="h-full bg-primary select-none"
          />
        </SliderPrimitive.Track>
        {previousRange && (
          <div
            aria-hidden
            data-slot="slider-previous-range"
            className="pointer-events-none absolute top-1/2 h-3 -translate-y-1/2 rounded-full border border-dashed border-muted-foreground"
            style={{
              left: `calc(${percentOf(previousRange[0], min, max)}% - 4px)`,
              right: `calc(${100 - percentOf(previousRange[1], min, max)}% - 4px)`,
            }}
          />
        )}
        {Array.from({ length: thumbCount }, (_, index) => (
          <SliderPrimitive.Thumb
            key={index}
            index={index}
            data-slot="slider-thumb"
            getAriaLabel={getAriaLabel}
            getAriaValueText={
              getAriaValueText
                ? (_formatted, thumbValue, thumbIndex) => getAriaValueText(thumbValue, thumbIndex)
                : undefined
            }
            className="relative block size-4 shrink-0 rounded-full border border-primary bg-background shadow-sm ring-ring/50 transition-[color,box-shadow] select-none after:absolute after:-inset-2 hover:ring-3 focus-visible:ring-3 focus-visible:outline-hidden active:ring-3 has-[:focus-visible]:ring-3 data-disabled:pointer-events-none data-disabled:opacity-50"
          />
        ))}
      </SliderPrimitive.Control>
    </SliderPrimitive.Root>
  )
}

export { Slider }
