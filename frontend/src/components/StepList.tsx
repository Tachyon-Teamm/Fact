import { Check, LoaderCircle } from 'lucide-react'
import type { Step } from '@/api/types'
import { cn } from '@/lib/utils'

/** Live checklist from Job.steps: a tick for done steps, a spinner on the current one. */
export function StepList({ steps }: { steps: Step[] }) {
  const rows = steps.length ? steps : [{ name: 'reading' as const, detail: 'Starting…', done: false }]
  const firstOpen = rows.findIndex((s) => !s.done)
  const current = firstOpen === -1 ? rows.length - 1 : firstOpen
  return (
    <ol aria-label="Progress" aria-live="polite" className="space-y-2.5">
      {rows.map((s, i) => {
        const done = s.done && i !== current
        const active = i === current
        return (
          <li key={`${s.name}-${i}`} className="flex items-center gap-3 text-[15px]">
            <span
              className={cn(
                'grid size-5 shrink-0 place-items-center rounded-full',
                done && 'bg-primary text-primary-foreground',
                active && 'text-primary',
              )}
            >
              {done ? (
                <Check aria-hidden className="size-3" strokeWidth={3} />
              ) : (
                <LoaderCircle aria-hidden className="size-5 animate-spin" />
              )}
            </span>
            <span className={cn('min-w-0 [overflow-wrap:anywhere]', done ? 'text-muted-foreground' : 'text-foreground')}>
              {s.detail}
              {active && <span className="sr-only"> (in progress)</span>}
            </span>
          </li>
        )
      })}
    </ol>
  )
}
