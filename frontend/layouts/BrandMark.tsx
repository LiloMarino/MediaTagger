import { TagIcon } from 'lucide-react'

// A marca: a tag num quadrado escuro e o nome.
export function BrandMark() {
  return (
    <>
      <span className="grid size-[30px] place-items-center rounded-[7px] bg-bar-2 text-foreground ring-1 ring-muted-foreground/40">
        <TagIcon className="size-[17px]" />
      </span>
      MediaTagger
    </>
  )
}
