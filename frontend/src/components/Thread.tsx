import { useEffect, useState } from 'react'
import { BookOpen, Check, CircleAlert, Copy, Link2, MessageSquareText, RotateCw } from 'lucide-react'
import { createShare } from '@/api/client'
import type { Job } from '@/api/types'
import { Button } from '@/components/ui/button'
import { useJob } from '@/hooks/useJob'
import { answerText } from '@/lib/answerText'
import { hasSources } from '@/lib/sources'
import type { ThreadItem } from '@/lib/thread'
import { BillCard } from './BillCard'
import { StepList } from './StepList'
import { UserMessage } from './UserMessage'
import { VerdictCard } from './VerdictCard'
import type { Selection } from './SourcesPanel'

export interface AnswerProps {
  jobId: string
  initial?: Job | null
  readOnly?: boolean
  selected?: Selection | null
  onCite?: (s: Selection) => void
  onJob?: (j: Job) => void
  onAsk?: (prefill: string) => void
  /** opens the Sources sheet for this answer; passed only when the right panel is hidden */
  onShowSources?: (jobId: string) => void
}

function Notice({ children, action }: { children: React.ReactNode; action?: React.ReactNode }) {
  return (
    <div role="status" className="flex flex-col gap-3 rounded-lg border bg-card p-4 sm:flex-row sm:items-center sm:justify-between">
      <p className="flex min-w-0 items-start gap-2.5 text-[15px] leading-6">
        <CircleAlert aria-hidden className="mt-0.5 size-5 shrink-0 text-muted-foreground" />
        <span className="min-w-0 [overflow-wrap:anywhere]">{children}</span>
      </p>
      {action}
    </div>
  )
}

function Actions({ job, onAsk, onShowSources }: { job: Job; onAsk?: (t: string) => void; onShowSources?: (id: string) => void }) {
  const [shared, setShared] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  const share = async () => {
    setBusy(true)
    setErr(null)
    try {
      const { share_url } = await createShare(job.job_id)
      setShared(share_url)
      if (typeof navigator.share === 'function' && window.matchMedia('(pointer: coarse)').matches) {
        await navigator.share({ title: 'Fact check', url: share_url }).catch(() => undefined)
      } else {
        await navigator.clipboard.writeText(share_url)
      }
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Could not create a link.')
    } finally {
      setBusy(false)
    }
  }
  const copy = async () => {
    await navigator.clipboard.writeText(answerText(job))
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }
  const first = job.result?.verdicts[0]?.claim.text
  const ask = () => onAsk?.(first ? `About "${first}": ` : 'About my bill: ')

  return (
    <div className="space-y-2">
      <div className="-ml-2 flex flex-wrap items-center gap-1">
        {onShowSources && hasSources(job) && (
          <Button variant="ghost" size="sm" className="min-h-10 text-foreground/80" onClick={() => onShowSources(job.job_id)}>
            <BookOpen aria-hidden />
            Sources
          </Button>
        )}
        <Button variant="ghost" size="sm" className="min-h-10 text-foreground/80" onClick={share} disabled={busy}>
          <Link2 aria-hidden />
          Share
        </Button>
        <Button variant="ghost" size="sm" className="min-h-10 text-foreground/80" onClick={copy}>
          {copied ? <Check aria-hidden /> : <Copy aria-hidden />}
          {copied ? 'Copied' : 'Copy'}
        </Button>
        {onAsk && (
          <Button variant="ghost" size="sm" className="min-h-10 text-foreground/80" onClick={ask}>
            <MessageSquareText aria-hidden />
            Ask about this…
          </Button>
        )}
      </div>
      {shared && (
        <p className="text-[13px] text-muted-foreground [overflow-wrap:anywhere]">
          Link copied:{' '}
          <a href={shared} className="text-primary underline">
            {shared}
          </a>
        </p>
      )}
      {err && (
        <p role="alert" className="text-[13px] text-destructive">
          {err}
        </p>
      )}
    </div>
  )
}

/** The answer on the left: live steps, then verdict and bill cards, then actions. */
export function Answer({ jobId, initial, readOnly, selected, onCite, onJob, onAsk, onShowSources }: AnswerProps) {
  const { job, stalled, failed, retry } = useJob(readOnly ? null : jobId, initial)

  useEffect(() => {
    if (job) onJob?.(job)
  }, [job, onJob])

  const retryBtn = (
    <Button variant="outline" size="sm" className="min-h-10 shrink-0" onClick={retry}>
      <RotateCw aria-hidden />
      Retry
    </Button>
  )

  if (failed) return <Notice action={retryBtn}>{failed}</Notice>
  if (job?.status === 'error') return <Notice>{job.error || 'This check failed.'}</Notice>

  if (job?.status === 'done' && job.result) {
    const r = job.result
    return (
      <div className="space-y-4">
        {r.title && <p className="text-[13px] text-muted-foreground [overflow-wrap:anywhere]">{r.title}</p>}
        {r.verdicts.map((v, i) => (
          <VerdictCard
            key={v.claim.claim_id || i}
            verdict={v}
            activeN={selected?.jobId === jobId && selected.verdict === i ? selected.n : null}
            onCite={onCite ? (n) => onCite({ jobId, verdict: i, n }) : undefined}
          />
        ))}
        {r.charges.length > 0 && <BillCard result={r} jobId={jobId} readOnly={readOnly} />}
        {r.verdicts.length === 0 && r.charges.length === 0 && <Notice>We found nothing we could check in this.</Notice>}
        {!readOnly ? (
          <Actions job={job} onAsk={onAsk} onShowSources={onShowSources} />
        ) : (
          onShowSources &&
          hasSources(job) && (
            <Button variant="ghost" size="sm" className="-ml-2 min-h-10 text-foreground/80" onClick={() => onShowSources(jobId)}>
              <BookOpen aria-hidden />
              Sources
            </Button>
          )
        )}
      </div>
    )
  }

  return (
    <div className="space-y-3">
      <StepList steps={job?.steps ?? []} />
      {stalled && <Notice action={retryBtn}>Still checking…</Notice>}
    </div>
  )
}

interface ThreadProps extends Omit<AnswerProps, 'jobId' | 'initial'> {
  items: ThreadItem[]
}

export function Thread({ items, ...rest }: ThreadProps) {
  return (
    <div className="space-y-8">
      {items.map((it) => (
        <section key={it.job_id} className="space-y-5" aria-label="Check">
          <UserMessage input={it.input} />
          <Answer jobId={it.job_id} {...rest} />
        </section>
      ))}
    </div>
  )
}
