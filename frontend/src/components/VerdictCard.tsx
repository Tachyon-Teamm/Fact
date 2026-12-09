import type { ClaimLabel, Verdict } from '@/api/types'
import { cn } from '@/lib/utils'
import { CitationChip } from './CitationChip'
import { EvidenceMap } from './EvidenceMap'
import { TracePanel } from './TracePanel'
import { VerdictBadge } from './VerdictBadge'

const ACCENT: Record<ClaimLabel, string> = {
  FALSE: 'border-l-v-false',
  TRUE: 'border-l-v-true',
  MISLEADING: 'border-l-v-warn',
  CANNOT_VERIFY: 'border-l-v-unknown/40',
}

interface Props {
  verdict: Verdict
  activeN?: number | null
  onCite?: (n: number) => void
}

function Quoted({ label, children, strong }: { label: string; children: string; strong?: boolean }) {
  return (
    <div className="min-w-0">
      <dt className="text-[13px] text-muted-foreground">{label}</dt>
      <dd
        className={cn(
          'mt-0.5 whitespace-pre-wrap [overflow-wrap:anywhere]',
          strong ? 'text-[17px] leading-7 font-medium text-foreground' : 'text-[15px] leading-6 text-foreground/85',
        )}
      >
        {children}
      </dd>
    </div>
  )
}

export function VerdictCard({ verdict, activeN, onCite }: Props) {
  const { claim, trace } = verdict
  const sources = [...verdict.citations, ...verdict.context_sources]
  return (
    <article
      className={cn('min-w-0 rounded-lg border border-l-4 bg-card px-4 py-4 sm:px-5', ACCENT[verdict.label] ?? ACCENT.CANNOT_VERIFY)}
      aria-label={`Verdict on: ${claim.text}`}
    >
      <header className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <VerdictBadge label={verdict.label} data-testid="verdict-badge" />
        <span className="text-[13px] text-muted-foreground tabular-nums">Confidence {verdict.confidence.toFixed(2)}</span>
      </header>

      <dl className="mt-4 space-y-3">
        <Quoted label="You said">{`“${claim.span}”`}</Quoted>
        <Quoted label="We checked" strong>
          {claim.text}
        </Quoted>
      </dl>

      <div className="mt-4">
        <EvidenceMap verdict={verdict} />
      </div>

      {sources.length > 0 ? (
        <div className="mt-2.5 flex flex-wrap gap-2" aria-label="Sources">
          {sources.map((c) => (
            <CitationChip key={`${c.tier}-${c.n}`} citation={c} active={activeN === c.n} onSelect={onCite} />
          ))}
        </div>
      ) : (
        <section data-testid="what-we-searched" className="mt-3 rounded-md border border-dashed p-3">
          <h4 className="text-[13px] font-medium">What we searched</h4>
          {trace.queries.length > 0 && (
            <ul className="mt-1.5 space-y-1 text-[13px] text-foreground/85">
              {trace.queries.map((q) => (
                <li key={q} className="[overflow-wrap:anywhere]">
                  {q}
                </li>
              ))}
            </ul>
          )}
          <p className="mt-2 text-[13px] text-muted-foreground">
            {Object.entries(trace.searched)
              .map(([k, v]) => `${v} ${k}`)
              .join(', ')}
          </p>
        </section>
      )}

      {verdict.next_step.text && (
        <div data-testid="next-step" className="mt-4 rounded-md bg-primary/[0.06] px-3.5 py-3">
          <p className="text-[13px] font-medium text-primary">Next step</p>
          <p className="mt-0.5 text-[15px] leading-6 [overflow-wrap:anywhere]">{verdict.next_step.text}</p>
        </div>
      )}

      <div className="mt-3">
        <TracePanel trace={trace} />
      </div>
    </article>
  )
}

