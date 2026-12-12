'use client'

import { Combobox as ComboboxPrimitive } from '@base-ui/react/combobox'
import { cn } from 'cn'
import { CheckIcon, ChevronDownIcon, XIcon } from 'lucide-react'

// Um bloco da lista: o cabeçalho e os itens que ele reúne.
type ComboboxGroup = { value: string; items: string[] }

type ComboboxProps = {
  items: string[]
  // Com `groupBy`, a lista vira blocos: cada item cai no bloco que a função devolve, que serve de
  // cabeçalho, e o filtro continua valendo sobre o texto inteiro do item.
  groupBy?: (item: string) => string
  // Um texto de apoio ao lado do item, como a contagem de fotos.
  itemDetail?: (item: string) => string | undefined
  value: string | null
  onValueChange: (value: string | null) => void
  placeholder?: string
  emptyText?: string
  disabled?: boolean
  id?: string
  className?: string
  'aria-invalid'?: boolean
}

function groupItems(items: string[], groupBy: (item: string) => string): ComboboxGroup[] {
  const groups = new Map<string, string[]>()
  for (const item of items) {
    const key = groupBy(item)
    groups.set(key, [...(groups.get(key) ?? []), item])
  }
  return [...groups].map(([value, grouped]) => ({ value, items: grouped }))
}

function Combobox({
  items,
  groupBy,
  itemDetail,
  value,
  onValueChange,
  placeholder,
  emptyText = 'Nada encontrado.',
  disabled,
  id,
  className,
  'aria-invalid': ariaInvalid,
}: ComboboxProps) {
  const renderItem = (item: string) => (
    <ComboboxPrimitive.Item
      key={item}
      value={item}
      data-slot="combobox-item"
      className="relative flex w-full cursor-default items-center gap-1.5 rounded-md py-1 pr-8 pl-1.5 text-sm outline-hidden select-none data-highlighted:bg-accent data-highlighted:text-accent-foreground data-disabled:pointer-events-none data-disabled:opacity-50"
    >
      <span className="flex-1 truncate">{item}</span>
      {itemDetail && (
        <span className="shrink-0 text-xs text-muted-foreground">{itemDetail(item)}</span>
      )}
      <ComboboxPrimitive.ItemIndicator
        render={
          <span className="pointer-events-none absolute right-2 flex size-4 items-center justify-center" />
        }
      >
        <CheckIcon className="size-4" />
      </ComboboxPrimitive.ItemIndicator>
    </ComboboxPrimitive.Item>
  )

  return (
    <ComboboxPrimitive.Root
      items={groupBy ? groupItems(items, groupBy) : items}
      value={value}
      onValueChange={onValueChange}
      disabled={disabled}
    >
      <div data-slot="combobox" className={cn('relative w-full', className)}>
        <ComboboxPrimitive.Input
          id={id}
          placeholder={placeholder}
          aria-invalid={ariaInvalid}
          data-slot="combobox-input"
          className="h-8 w-full min-w-0 rounded-lg border border-input bg-transparent py-1 pr-14 pl-2.5 text-base transition-colors outline-none placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 disabled:pointer-events-none disabled:cursor-not-allowed disabled:bg-input/50 disabled:opacity-50 aria-invalid:border-destructive aria-invalid:ring-3 aria-invalid:ring-destructive/20 md:text-sm"
        />
        <div className="absolute inset-y-0 right-1 flex items-center gap-0.5">
          <ComboboxPrimitive.Clear
            data-slot="combobox-clear"
            aria-label="Limpar"
            className="flex size-6 items-center justify-center rounded-md text-muted-foreground outline-none hover:bg-muted hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50 disabled:pointer-events-none [&_svg]:size-3.5"
          >
            <XIcon />
          </ComboboxPrimitive.Clear>
          <ComboboxPrimitive.Trigger
            data-slot="combobox-trigger"
            aria-label="Abrir a lista"
            className="flex size-6 items-center justify-center rounded-md text-muted-foreground outline-none hover:bg-muted hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50 disabled:pointer-events-none [&_svg]:size-4"
          >
            <ChevronDownIcon />
          </ComboboxPrimitive.Trigger>
        </div>
      </div>
      <ComboboxPrimitive.Portal>
        <ComboboxPrimitive.Positioner sideOffset={4} className="isolate z-50">
          <ComboboxPrimitive.Popup
            data-slot="combobox-content"
            className="relative isolate z-50 max-h-(--available-height) w-(--anchor-width) min-w-36 origin-(--transform-origin) overflow-hidden rounded-lg bg-popover text-popover-foreground shadow-md ring-1 ring-foreground/10 duration-100 data-open:animate-in data-open:fade-in-0 data-open:zoom-in-95 data-closed:animate-out data-closed:fade-out-0 data-closed:zoom-out-95"
          >
            <ComboboxPrimitive.Empty className="px-2.5 py-2 text-sm text-muted-foreground empty:hidden">
              {emptyText}
            </ComboboxPrimitive.Empty>
            <ComboboxPrimitive.List className="max-h-64 scroll-py-1 overflow-y-auto p-1">
              {groupBy
                ? (group: ComboboxGroup) => (
                    <ComboboxPrimitive.Group key={group.value} items={group.items}>
                      <ComboboxPrimitive.GroupLabel
                        data-slot="combobox-group-label"
                        className="px-1.5 pt-2 pb-1 text-xs font-medium text-muted-foreground"
                      >
                        {group.value}
                      </ComboboxPrimitive.GroupLabel>
                      <ComboboxPrimitive.Collection>{renderItem}</ComboboxPrimitive.Collection>
                    </ComboboxPrimitive.Group>
                  )
                : renderItem}
            </ComboboxPrimitive.List>
          </ComboboxPrimitive.Popup>
        </ComboboxPrimitive.Positioner>
      </ComboboxPrimitive.Portal>
    </ComboboxPrimitive.Root>
  )
}

export { Combobox }
export type { ComboboxProps }
