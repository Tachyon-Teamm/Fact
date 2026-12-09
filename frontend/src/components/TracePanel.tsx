import { useState } from 'react'
import { ChevronRight } from 'lucide-react'
import type { Trace } from '@/api/types'
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '@/components/ui/collapsible'
import { cn } from '@/lib/utils'

const cell = (v: unknown) => (v === null || v === undefined ? '' : typeof v === 'boolean' ? (v ? 'yes' : 'no') : String(v))

function Table({ rows, caption }: { rows: Record<string, unknown>[]; caption: string }) {
  if (!rows.length) return <p className="text-[13px] text-muted-foreground">{caption}: none</p>
  const cols = Array.from(new Set(rows.flatMap((r) => Object.keys(r))))
  return (
    <div className="-mx-1 overflow-x-auto px-1">
      <table className="w-full min-w-max border-collapse text-left text-[13px]">
        <caption className="pb-1.5 text-left text-[13px] font-medium text-foreground">{caption}</caption>
        <thead>
          <tr className="border-b text-muted-foreground">
            {cols.map((c) => (
              <th key={c} scope="col" className="py-1.5 pr-4 font-normal">
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} className="border-b border-border/60 last:border-0">
              {cols.map((c) => (
                <td key={c} className="max-w-[28rem] py-1.5 pr-4 align-top tabular-nums [overflow-wrap:anywhere]">
                  {cell(r[c])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function SearchedCounts({ searched }: { searched: Record<string, number> }) {
  const entries = Object.entries(searched)
  if (!entries.length) return null
  return (
    <dl className="flex flex-wrap gap-x-5 gap-y-1 text-[13px]">
      {entries.map(([k, v]) => (
        <div key={k} className="flex gap-1.5">
          <dt className="text-muted-foreground">{k}</dt>
          <dd className="font-medium tabular-nums">{v}</dd>
        </div>
      ))}
    </dl>
  )
}

/** "How we checked": everything we looked at and why each item was kept or dropped (ENGINE §8.3). */
export function TracePanel({ trace }: { trace: Trace }) {
  const [open, setOpen] = useState(false)
  const scores = Object.entries(trace.scores)
  return (
    <Collapsible open={open} onOpenChange={setOpen}>
      <CollapsibleTrigger className="-ml-1 inline-flex min-h-9 items-center gap-1 rounded-md px-1 text-[13px] font-medium text-foreground/80 hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none">
        <ChevronRight aria-hidden className={cn('size-4 transition-transform', open && 'rotate-90')} />
        How we checked
      </CollapsibleTrigger>
      <CollapsibleContent>
        <div data-testid="trace" className="mt-2 space-y-4 rounded-md bg-muted/60 p-3 sm:p-4">
          <section>
            <h4 className="mb-1.5 text-[13px] font-medium">Searches we ran</h4>
            {trace.queries.length ? (
              <ul className="space-y-1 text-[13px]">
                {trace.queries.map((q) => (
                  <li key={q} className="[overflow-wrap:anywhere]">
                    {q}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-[13px] text-muted-foreground">none</p>
            )}
          </section>
          <section>
            <h4 className="mb-1.5 text-[13px] font-medium">Documents searched</h4>
            <SearchedCounts searched={trace.searched} />
          </section>
          <Table rows={trace.kept} caption="Kept" />
          <FilteredSummary rows={trace.rejected} />
          <Table rows={trace.rejected.filter((r) => !ROUTINE[reasonOf(r)])} caption="Problems" />
          {scores.length > 0 && (
            <section>
              <h4 className="mb-1.5 text-[13px] font-medium">Scores</h4>
              <dl className="flex flex-wrap gap-x-5 gap-y-1 text-[13px]">
                {scores.map(([k, v]) => (
                  <div key={k} className="flex gap-1.5">
                    <dt className="text-muted-foreground">{k}</dt>
                    <dd className="font-medium tabular-nums">{v}</dd>
                  </div>
                ))}
              </dl>
            </section>
          )}
        </div>
      </CollapsibleContent>
    </Collapsible>
  )
}

// Routine filtering steps, not errors: summarised in one line instead of a long table.
const ROUTINE: Record<string, string> = {
  domain_cap: 'enough from that site already',
  below_top_k: 'ranked lower',
  duplicate: 'duplicate',
  not_allowlisted: 'not an official source',
  low_relevance: 'not relevant',
  rerank_unavailable: 'simple ranking used',
}

function reasonOf(r: Record<string, unknown>): string {
  return String(r.reason ?? '').split(':')[0]
}

function FilteredSummary({ rows }: { rows: Record<string, unknown>[] }) {
  const counts = new Map<string, number>()
  for (const r of rows) {
    const k = reasonOf(r)
    if (ROUTINE[k]) counts.set(k, (counts.get(k) ?? 0) + 1)
  }
  if (!counts.size) return null
  return (
    <section>
      <h4 className="mb-1.5 text-[13px] font-medium">Filtered out</h4>
      <p className="text-[13px] text-muted-foreground">
        {[...counts].map(([k, n]) => `${n} ${ROUTINE[k]}`).join(' · ')}
      </p>
    </section>
  )
}
