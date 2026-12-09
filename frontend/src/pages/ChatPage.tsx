import { useCallback, useEffect, useReducer, useRef, useState } from 'react'
import { BookOpen, Menu, SquarePen } from 'lucide-react'
import { createCheck, getUploadUrl, uploadFile } from '@/api/client'
import type { CheckRequest, Job } from '@/api/types'
import { Composer, type ComposerHandle } from '@/components/Composer'
import { DropOverlay } from '@/components/DropOverlay'
import { EmptyState, type Example } from '@/components/EmptyState'
import { ErrorBoundary } from '@/components/ErrorBoundary'
import { ModelStatus } from '@/components/ModelStatus'
import { Sidebar, Wordmark } from '@/components/Sidebar'
import type { Selection } from '@/components/SourcesPanel'
import { Thread } from '@/components/Thread'
import { Sheet, SheetContent, SheetDescription, SheetTitle } from '@/components/ui/sheet'
import { useMediaQuery } from '@/hooks/useMediaQuery'
import { getClientId } from '@/lib/clientId'
import { addHistory, loadHistory, type HistoryEntry } from '@/lib/history'
import { buildRequest } from '@/lib/input'
import { hasSources } from '@/lib/sources'
import { threadReducer, type UserInput } from '@/lib/thread'
import { Column, SourcesArea, WIDE } from './Layout'


export function ChatPage() {
  const [items, dispatch] = useReducer(threadReducer, [])
  const [jobs, setJobs] = useState<Record<string, Job>>({})
  const [selected, setSelected] = useState<Selection | null>(null)
  const [focusJob, setFocusJob] = useState<string | null>(null)
  const [sheetOpen, setSheetOpen] = useState(false)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [history, setHistory] = useState<HistoryEntry[]>(() => loadHistory())
  const [busy, setBusy] = useState(false)
  const composer = useRef<ComposerHandle>(null)
  const scroller = useRef<HTMLDivElement>(null)
  /** local object URLs of image previews in the thread; revoked when the thread is cleared/replaced or on unmount */
  const previews = useRef<string[]>([])
  const revokePreviews = useCallback(() => {
    previews.current.forEach((u) => URL.revokeObjectURL(u))
    previews.current = []
  }, [])
  useEffect(() => revokePreviews, [revokePreviews])
  const wide = useMediaQuery(WIDE)

  useEffect(() => {
    const el = scroller.current
    if (el && items.length) el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' })
  }, [items.length])

  const onJob = useCallback((j: Job) => {
    setJobs((m) => (m[j.job_id] === j ? m : { ...m, [j.job_id]: j }))
  }, [])

  const onCite = useCallback(
    (s: Selection) => {
      setSelected(s)
      if (!wide) setSheetOpen(true)
    },
    [wide],
  )

  const onShowSources = useCallback((jobId: string) => {
    setSelected(null)
    setFocusJob(jobId)
    setSheetOpen(true)
  }, [])

  const onAsk = useCallback((t: string) => composer.current?.prefill(t), [])

  const submit = async ({ text, file }: { text: string; file: File | null }) => {
    setBusy(true)
    try {
      const client_id = getClientId()
      let req: CheckRequest
      if (file) {
        const presign = await getUploadUrl(file)
        const upload_key = await uploadFile(file, presign)
        // a URL typed next to the file still goes into `url`
        req = { upload_key, content_type: file.type, client_id, text: text || null, url: buildRequest(text, client_id).url }
      } else {
        req = buildRequest(text, client_id)
      }
      const { job_id } = await createCheck(req)
      const previewUrl = file?.type.startsWith('image/') ? URL.createObjectURL(file) : undefined
      if (previewUrl) previews.current.push(previewUrl)
      const input: UserInput = {
        text: req.text ?? null,
        url: req.url ?? null,
        fileName: file?.name,
        contentType: file?.type,
        previewUrl,
      }
      dispatch({ type: 'add', item: { job_id, input } })
      setSelected(null)
      setFocusJob(null)
      setHistory(addHistory({ job_id, preview: text || req.url || file?.name || 'Check', at: Date.now() }))
    } finally {
      setBusy(false)
    }
  }

  const openPast = (h: HistoryEntry) => {
    revokePreviews()
    setFocusJob(null)
    dispatch({ type: 'open', item: { job_id: h.job_id, input: { text: h.preview } } })
    setSelected(null)
    setDrawerOpen(false)
  }

  const newCheck = () => {
    revokePreviews()
    setFocusJob(null)
    dispatch({ type: 'clear' })
    setSelected(null)
    setDrawerOpen(false)
    composer.current?.focus()
  }

  const onExample = (e: Example) => {
    if (e.pickFile) composer.current?.openPicker()
    else composer.current?.prefill(e.text)
  }

  const panelJobId = selected?.jobId ?? focusJob ?? items[items.length - 1]?.job_id
  const panelJob = panelJobId ? (jobs[panelJobId] ?? null) : null
  const activeId = items.length === 1 ? items[0].job_id : null

  const sidebar = <Sidebar history={history} activeId={activeId} onOpen={openPast} onNew={newCheck} />

  return (
    <div className="flex h-dvh overflow-hidden">
      <DropOverlay onFile={(f) => composer.current?.attach(f)} />

      <aside className="hidden w-[264px] shrink-0 border-r bg-secondary/40 lg:block">{sidebar}</aside>
      <Sheet open={drawerOpen} onOpenChange={setDrawerOpen}>
        <SheetContent side="left" className="w-[85vw] max-w-[300px] gap-0 bg-background p-0">
          <SheetTitle className="sr-only">Past checks</SheetTitle>
          <SheetDescription className="sr-only">Checks you ran on this device.</SheetDescription>
          {sidebar}
        </SheetContent>
      </Sheet>

      <div className="flex min-w-0 flex-1 flex-col">
        <ModelStatus />
        <header className="flex h-14 shrink-0 items-center justify-between gap-2 border-b px-2 lg:hidden">
          <button
            type="button"
            aria-label="Open past checks"
            onClick={() => setDrawerOpen(true)}
            className="grid size-11 place-items-center rounded-md hover:bg-secondary"
          >
            <Menu aria-hidden className="size-5" />
          </button>
          <Wordmark />
          <div className="flex">
            {!wide && hasSources(panelJob ?? undefined) && (
              <button
                type="button"
                aria-label="Show sources"
                onClick={() => setSheetOpen(true)}
                className="grid size-11 place-items-center rounded-md hover:bg-secondary"
              >
                <BookOpen aria-hidden className="size-5" />
              </button>
            )}
            <button
              type="button"
              aria-label="New check"
              onClick={newCheck}
              className="grid size-11 place-items-center rounded-md hover:bg-secondary"
            >
              <SquarePen aria-hidden className="size-5" />
            </button>
          </div>
        </header>

        <main ref={scroller} className="min-h-0 flex-1 overflow-y-auto">
          <Column>
            <div className="py-6 sm:py-8">
              {items.length === 0 ? (
                <EmptyState onExample={onExample} />
              ) : (
                <ErrorBoundary key={items[0]?.job_id}>
                  <Thread
                    items={items}
                    selected={selected}
                    onCite={onCite}
                    onJob={onJob}
                    onAsk={onAsk}
                    onShowSources={wide ? undefined : onShowSources}
                  />
                </ErrorBoundary>
              )}
            </div>
          </Column>
        </main>

        <div className="shrink-0 bg-background pt-1 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
          <Column>
            <Composer ref={composer} onSubmit={submit} busy={busy} />
            <p className="mt-2 text-center text-xs text-muted-foreground">
              Answers quote official sources. Open them before you share.
            </p>
          </Column>
        </div>
      </div>

      <SourcesArea job={panelJob} selected={selected} sheetOpen={sheetOpen} onSheetOpen={setSheetOpen} hidden={items.length === 0} />
    </div>
  )
}
