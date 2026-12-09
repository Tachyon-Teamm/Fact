import type { ReactNode } from 'react'
import type { Job } from '@/api/types'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet'
import { SourcesPanel, type Selection } from '@/components/SourcesPanel'
import { useMediaQuery } from '@/hooks/useMediaQuery'

export const WIDE = '(min-width: 1280px)'

/** Right Sources panel on wide screens; a bottom sheet below that. */
export function SourcesArea({
  job,
  selected,
  sheetOpen,
  onSheetOpen,
  hidden,
}: {
  job: Job | null
  selected: Selection | null
  sheetOpen: boolean
  onSheetOpen: (o: boolean) => void
  /** hide the desktop panel (e.g. on the empty state) */
  hidden?: boolean
}) {
  const wide = useMediaQuery(WIDE)
  if (wide) {
    if (hidden) return null
    return (
      <aside aria-label="Sources" className="hidden w-[360px] shrink-0 flex-col border-l bg-background xl:flex">
        <div className="flex h-14 shrink-0 items-center px-5">
          <h2 className="text-[15px] font-semibold">Sources</h2>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto px-5 pb-6">
          <SourcesPanel job={job} selected={selected} />
        </div>
      </aside>
    )
  }
  return (
    <Sheet open={sheetOpen} onOpenChange={onSheetOpen}>
      <SheetContent side="bottom" className="max-h-[82dvh] gap-0 rounded-t-2xl pb-[env(safe-area-inset-bottom)]">
        <SheetHeader className="pb-2">
          <SheetTitle>Sources</SheetTitle>
          <SheetDescription className="sr-only">The official sources behind this answer.</SheetDescription>
        </SheetHeader>
        <div className="min-h-0 overflow-y-auto px-4 pb-6">
          <SourcesPanel job={job} selected={selected} />
        </div>
      </SheetContent>
    </Sheet>
  )
}

export function Column({ children }: { children: ReactNode }) {
  return <div className="mx-auto w-full max-w-[760px] min-w-0 px-4 sm:px-6">{children}</div>
}
