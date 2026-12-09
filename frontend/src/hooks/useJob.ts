import { useCallback, useEffect, useRef, useState } from 'react'
import limits from '@config/limits.json'
import { getJob } from '@/api/client'
import type { Job } from '@/api/types'

/** After this long without a final state, show "Still checking…" + Retry (A.md Review Focus 1). */
export const STALL_MS = limits.stall_after_ms
/** Consecutive failed polls before we stop and show the error. */
const MAX_FAILURES = 3

const isFinal = (j: Job | null) => j?.status === 'done' || j?.status === 'error'

/**
 * Polls GET /jobs/{id} every `poll_interval_ms` until done or error.
 * setTimeout chain (never stacks after a tab sleep); fetches at once when the tab becomes visible.
 */
export function useJob(jobId: string | null, initial?: Job | null) {
  const [job, setJob] = useState<Job | null>(initial ?? null)
  const [stalled, setStalled] = useState(false)
  const [failed, setFailed] = useState<string | null>(null)

  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const startedAt = useRef(0)
  const inFlight = useRef(false)
  const failures = useRef(0)
  const final = useRef(isFinal(initial ?? null))
  const alive = useRef(true)
  const pollRef = useRef<() => void>(() => {})

  const clear = () => {
    if (timer.current) clearTimeout(timer.current)
    timer.current = null
  }

  const poll = useCallback(async () => {
    if (!jobId || final.current || inFlight.current) return
    clear()
    inFlight.current = true
    try {
      const j = await getJob(jobId)
      if (!alive.current) return
      failures.current = 0
      setJob(j)
      if (isFinal(j)) {
        final.current = true
        return
      }
    } catch (e) {
      if (!alive.current) return
      failures.current += 1
      if (failures.current >= MAX_FAILURES) {
        setFailed(e instanceof Error ? e.message : 'Something went wrong.')
        return
      }
    } finally {
      inFlight.current = false
    }
    if (Date.now() - startedAt.current >= STALL_MS) {
      setStalled(true)
      return
    }
    timer.current = setTimeout(() => pollRef.current(), limits.poll_interval_ms)
  }, [jobId])

  useEffect(() => {
    pollRef.current = () => void poll()
  }, [poll])

  const restart = useCallback(() => {
    if (final.current) return
    clear()
    startedAt.current = Date.now()
    failures.current = 0
    setStalled(false)
    setFailed(null)
    void poll()
  }, [poll])

  useEffect(() => {
    alive.current = true
    if (jobId && !final.current) {
      startedAt.current = Date.now()
      void poll()
    }
    const onVisible = () => {
      if (document.visibilityState === 'visible') restart()
    }
    document.addEventListener('visibilitychange', onVisible)
    return () => {
      alive.current = false
      clear()
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [jobId, poll, restart])

  return { job, stalled, failed, retry: restart }
}
