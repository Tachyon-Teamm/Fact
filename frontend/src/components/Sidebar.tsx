import { Download, SquarePen } from 'lucide-react'
import type { HistoryEntry } from '@/lib/history'
import { formatDateTime } from '@/lib/format'
import { useInstallPrompt } from '@/lib/useInstallPrompt'
import { cn } from '@/lib/utils'

interface Props {
  history: HistoryEntry[]
  activeId?: string | null
  onOpen: (e: HistoryEntry) => void
  onNew: () => void
}

export function Wordmark() {
  return (
    <span className="inline-flex items-center gap-2 text-[17px] font-semibold tracking-[-0.01em]">
      <span aria-hidden className="grid size-7 place-items-center rounded-md bg-primary text-[15px] font-bold text-primary-foreground">
        F
      </span>
      Fact
    </span>
  )
}

/** Past checks from localStorage (no login). A drawer on phones. */
export function Sidebar({ history, activeId, onOpen, onNew }: Props) {
  const { canInstall, promptInstall } = useInstallPrompt()
  return (
    <nav aria-label="Past checks" className="flex h-full min-h-0 flex-col">
      <div className="flex h-14 shrink-0 items-center justify-between gap-2 px-4">
        <Wordmark />
        {canInstall && (
          <button
            type="button"
            onClick={() => void promptInstall()}
            className="inline-flex min-h-9 items-center gap-1.5 rounded-md px-2 text-[13px] font-medium text-primary hover:bg-primary/[0.06]"
          >
            <Download aria-hidden className="size-4" />
            Install app
          </button>
        )}
      </div>
      <div className="px-3">
        <button
          type="button"
          onClick={onNew}
          className="flex min-h-10 w-full items-center gap-2.5 rounded-md border bg-card px-3 text-[14px] font-medium hover:border-primary/40 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
        >
          <SquarePen aria-hidden className="size-4 text-primary" />
          New check
        </button>
      </div>
      <h2 className="mt-6 px-4 pb-1.5 text-[13px] font-medium text-muted-foreground">Past checks</h2>
      <div className="min-h-0 flex-1 overflow-y-auto px-2 pb-3">
        {history.length === 0 ? (
          <p className="px-2 text-[13px] leading-5 text-muted-foreground">Your checks appear here. They stay on this device.</p>
        ) : (
          <ul className="space-y-0.5">
            {history.map((h) => (
              <li key={h.job_id}>
                <button
                  type="button"
                  onClick={() => onOpen(h)}
                  aria-current={activeId === h.job_id ? 'true' : undefined}
                  className={cn(
                    'w-full rounded-md px-2.5 py-2 text-left hover:bg-secondary focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none',
                    activeId === h.job_id && 'bg-secondary',
                  )}
                >
                  <span className="line-clamp-2 text-[14px] leading-5 [overflow-wrap:anywhere]">{h.preview}</span>
                  <span className="mt-0.5 block text-xs text-muted-foreground">{formatDateTime(h.at)}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </nav>
  )
}
