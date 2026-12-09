import type { Citation } from '@/api/types'
import { cn } from '@/lib/utils'

interface Props {
  citation: Citation
  active?: boolean
  onSelect?: (n: number) => void
}

/** `[n] Publisher`. Selects the source in the Sources panel (or opens the sheet on phones). */
export function CitationChip({ citation, active, onSelect }: Props) {
  return (
    <button
      type="button"
      onClick={() => onSelect?.(citation.n)}
      aria-pressed={active}
      className={cn(
        'inline-flex min-h-11 max-w-full min-w-0 items-center gap-1.5 rounded-md border px-2.5 sm:min-h-9 sm:px-2 text-left text-[13px] transition-colors',
        'focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none',
        active
          ? 'border-primary bg-primary text-primary-foreground'
          : 'border-primary/25 bg-primary/[0.04] text-primary hover:bg-primary/10',
      )}
    >
      <span className="font-semibold tabular-nums">[{citation.n}]</span>
      <span className="truncate">{citation.publisher}</span>
    </button>
  )
}
