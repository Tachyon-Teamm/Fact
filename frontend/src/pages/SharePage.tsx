import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { getShare } from '@/api/client'
import type { Job } from '@/api/types'
import { ErrorBoundary } from '@/components/ErrorBoundary'
import { Wordmark } from '@/components/Sidebar'
import type { Selection } from '@/components/SourcesPanel'
import { Answer } from '@/components/Thread'
import { useMediaQuery } from '@/hooks/useMediaQuery'
import { Column, SourcesArea, WIDE } from './Layout'

/** /s/:token: the same cards, read-only. No composer, no Share, no complaint drafting. */
export function SharePage() {
  const { token = '' } = useParams()
  const [job, setJob] = useState<Job | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [selected, setSelected] = useState<Selection | null>(null)
  const [sheetOpen, setSheetOpen] = useState(false)
  const wide = useMediaQuery(WIDE)

  useEffect(() => {
    let live = true
    getShare(token)
      .then((j) => live && setJob(j))
      .catch((e: unknown) => live && setError(e instanceof Error ? e.message : 'This link does not work.'))
    return () => {
      live = false
    }
  }, [token])

  const onCite = useCallback(
    (s: Selection) => {
      setSelected(s)
      if (!wide) setSheetOpen(true)
    },
    [wide],
  )

  return (
    <div className="flex h-dvh overflow-hidden">
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center justify-between border-b px-4">
          <Link to="/" aria-label="Fact home">
            <Wordmark />
          </Link>
          <Link
            to="/"
            className="inline-flex min-h-10 items-center rounded-md bg-primary px-3.5 text-[14px] font-medium text-primary-foreground hover:bg-primary/90"
          >
            Check something
          </Link>
        </header>
        <main className="min-h-0 flex-1 overflow-y-auto">
          <Column>
            <div className="py-6 sm:py-8">
              <p className="mb-4 text-[13px] text-muted-foreground">A shared check</p>
              {error && (
                <p role="alert" className="rounded-lg border bg-card p-4 text-[15px]">
                  {error}
                </p>
              )}
              {!job && !error && <p className="text-[15px] text-muted-foreground">Loading…</p>}
              {job && (
                <ErrorBoundary>
                  <Answer
                    jobId={job.job_id}
                    initial={job}
                    readOnly
                    selected={selected}
                    onCite={onCite}
                    onShowSources={wide ? undefined : () => setSheetOpen(true)}
                  />
                </ErrorBoundary>
              )}
            </div>
          </Column>
        </main>
      </div>
      <SourcesArea job={job} selected={selected} sheetOpen={sheetOpen} onSheetOpen={setSheetOpen} />
    </div>
  )
}
