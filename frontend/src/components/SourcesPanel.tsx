import { useEffect, useRef } from 'react'
import { ExternalLink } from 'lucide-react'
import type { Citation, Job, Stance } from '@/api/types'
import { formatDate, hostOf } from '@/lib/format'
import { cn } from '@/lib/utils'
import { Favicon } from './Favicon'

export interface Selection {
  jobId: string
  verdict: number
  n: number
}

const STANCE: Record<Stance, string> = { REFUTES: 'Refutes', SUPPORTS: 'Supports', NOT_ENOUGH_INFO: 'Not enough info' }
const archiveBase = () => (import.meta.env.VITE_ARCHIVE_URL ?? '').replace(/\/$/, '')

const anchor = (jobId: string, v: number, n: number) => `src-${jobId}-${v}-${n}`

function SourceItem({ c, id, active }: { c: Citation; id: string; active: boolean }) {
  const archive = c.snapshot_key && archiveBase() ? `${archiveBase()}/${c.snapshot_key}` : null
  return (
    <li
      id={id}
      className={cn(
        'scroll-mt-4 rounded-lg border bg-card p-3.5 transition-shadow',
        active && 'border-primary ring-2 ring-primary/20',
      )}
    >
      <div className="flex items-start gap-2.5">
        <span className="mt-px text-[13px] font-semibold text-primary tabular-nums">[{c.n}]</span>
        <div className="min-w-0 flex-1">
          <div className="flex min-w-0 items-center gap-2">
            <Favicon domain={c.domain} />
            <span className="truncate text-[14px] font-medium">{c.publisher}</span>
          </div>
          <p className="mt-0.5 text-[13px] text-muted-foreground">
            {[c.domain, formatDate(c.published_at), c.tier === 'CTX' ? 'Context' : STANCE[c.stance]].filter(Boolean).join(', ')}
          </p>
        </div>
      </div>
      <blockquote className="mt-2.5 border-l-2 border-primary/40 pl-3 text-[14px] leading-6 [overflow-wrap:anywhere]">
        {c.quote}
      </blockquote>
      <div className="mt-2.5 flex flex-wrap gap-x-4 gap-y-1 text-[13px]">
        <a
          href={c.deep_link || c.url}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex min-h-11 items-center sm:min-h-8 gap-1 font-medium text-primary hover:underline"
        >
          Open at quote
          <ExternalLink aria-hidden className="size-3.5" />
        </a>
        {archive && (
          <a href={archive} target="_blank" rel="noopener noreferrer" className="inline-flex min-h-11 items-center sm:min-h-8 text-muted-foreground hover:underline">
            Archived copy
          </a>
        )}
      </div>
    </li>
  )
}

/** All citations of one answer. Right panel on desktop, bottom sheet on phones. */
export function SourcesPanel({ job, selected }: { job: Job | null; selected: Selection | null }) {
  const root = useRef<HTMLDivElement>(null)
  const result = job?.result

  useEffect(() => {
    if (!selected || !job || selected.jobId !== job.job_id) return
    const el = root.current?.querySelector(`#${CSS.escape(anchor(job.job_id, selected.verdict, selected.n))}`)
    el?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }, [selected, job])

  const refs = (result?.charges ?? []).flatMap((f) =>
    f.checks.filter((c) => c.ref).map((c) => ({ line: f.name_raw, ref: c.ref! })),
  )
  const groups = (result?.verdicts ?? []).map((v, i) => ({ v, i })).filter(({ v }) => v.citations.length + v.context_sources.length > 0)
  const empty = !groups.length && !refs.length

  return (
    <div ref={root} className="space-y-6">
      {empty && (
        <p className="text-[14px] leading-6 text-muted-foreground">
          {!job
            ? 'The sources behind an answer appear here.'
            : job.status === 'done'
              ? 'No sources were cited for this answer.'
              : 'Sources appear here when the check is done.'}
        </p>
      )}
      {groups.map(({ v, i }) => (
        <section key={i} aria-label={`Sources for: ${v.claim.text}`}>
          {groups.length > 1 && <h3 className="mb-2 line-clamp-2 text-[13px] font-medium text-muted-foreground">{v.claim.text}</h3>}
          <ol className="space-y-3">
            {v.citations.map((c) => (
              <SourceItem
                key={c.n}
                c={c}
                id={anchor(job!.job_id, i, c.n)}
                active={selected?.jobId === job!.job_id && selected.verdict === i && selected.n === c.n}
              />
            ))}
          </ol>
          {v.context_sources.length > 0 && (
            <>
              <h4 className="mt-4 mb-2 text-[13px] font-medium text-muted-foreground">Fact-checkers (context, not scored)</h4>
              <ol className="space-y-3">
                {v.context_sources.map((c) => (
                  <SourceItem
                    key={`ctx-${c.n}`}
                    c={c}
                    id={anchor(job!.job_id, i, c.n)}
                    active={selected?.jobId === job!.job_id && selected.verdict === i && selected.n === c.n}
                  />
                ))}
              </ol>
            </>
          )}
        </section>
      ))}
      {refs.length > 0 && (
        <section aria-label="Official price references">
          <h3 className="mb-2 text-[13px] font-medium text-muted-foreground">Official price references</h3>
          <ol className="space-y-3">
            {refs.map(({ line, ref }, k) => (
              <li key={k} className="rounded-lg border bg-card p-3.5">
                <div className="flex min-w-0 items-center gap-2">
                  <Favicon domain={hostOf(ref.source_url)} />
                  <span className="truncate text-[14px] font-medium">{hostOf(ref.source_url)}</span>
                </div>
                <p className="mt-0.5 text-[13px] text-muted-foreground [overflow-wrap:anywhere]">
                  {line}, as of {ref.as_of}
                </p>
                {ref.quote && (
                  <blockquote className="mt-2.5 border-l-2 border-primary/40 pl-3 text-[14px] leading-6 [overflow-wrap:anywhere]">
                    {ref.quote}
                  </blockquote>
                )}
                <a
                  href={ref.source_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="mt-2 inline-flex min-h-11 items-center sm:min-h-8 gap-1 text-[13px] font-medium text-primary hover:underline"
                >
                  Open source
                  <ExternalLink aria-hidden className="size-3.5" />
                </a>
              </li>
            ))}
          </ol>
        </section>
      )}
    </div>
  )
}
