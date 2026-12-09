import { HeartPulse, MessageSquareText, Receipt, SquarePlay, type LucideIcon } from 'lucide-react'

export interface Example {
  label: string
  text: string
  Icon: LucideIcon
  /** opens the file picker instead of filling text */
  pickFile?: boolean
}

const EXAMPLES: Example[] = [
  {
    label: 'A ₹5000 scheme forward',
    text: 'Forwarded as received: Government is giving Rs 5000 to every woman under a new scheme. Register before Sunday at the link below.',
    Icon: MessageSquareText,
  },
  {
    label: 'A health claim',
    text: 'Drinking warm water with lemon every morning cures diabetes.',
    Icon: HeartPulse,
  },
  {
    label: 'A YouTube link',
    text: 'https://www.youtube.com/watch?v=example',
    Icon: SquarePlay,
  },
  { label: 'Check a pharmacy bill', text: '', Icon: Receipt, pickFile: true },
]

export function EmptyState({ onExample }: { onExample: (e: Example) => void }) {
  return (
    <div className="mx-auto flex max-w-[560px] flex-col items-start py-10 sm:items-center sm:py-16 sm:text-center">
      <h1 className="text-[32px] leading-tight font-semibold tracking-[-0.02em] sm:text-[40px]">Is this true?</h1>
      <p className="mt-3 max-w-[30rem] text-[16px] leading-7 text-muted-foreground">
        Drop a forward, screenshot, link, video or pharmacy bill. We check it against official sources only.
      </p>
      <ul className="mt-8 grid w-full gap-2 sm:grid-cols-2">
        {EXAMPLES.map((e) => (
          <li key={e.label}>
            <button
              type="button"
              data-testid="example-chip"
              onClick={() => onExample(e)}
              className="flex min-h-12 w-full items-center gap-3 rounded-lg border bg-card px-3.5 py-2.5 text-left text-[14px] transition-colors hover:border-primary/40 hover:bg-primary/[0.03] focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
            >
              <e.Icon aria-hidden className="size-[18px] shrink-0 text-primary" />
              {e.label}
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}
