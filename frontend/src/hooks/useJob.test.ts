import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import limits from '@config/limits.json'
import claimsDone from '@fixtures/job_done_claims.json'
import jobError from '@fixtures/job_error.json'
import jobRunning from '@fixtures/job_running.json'
import type { Job } from '@/api/types'

const getJob = vi.fn<(id: string) => Promise<Job>>()
vi.mock('@/api/client', () => ({ getJob: (id: string) => getJob(id) }))

const { useJob, STALL_MS } = await import('./useJob')

const running = jobRunning as unknown as Job
const done = claimsDone as unknown as Job
const tick = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms))

describe('useJob', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    getJob.mockReset()
  })
  afterEach(() => vi.useRealTimers())

  it('polls every poll_interval_ms and stops at done', async () => {
    getJob.mockResolvedValueOnce(running).mockResolvedValueOnce(running).mockResolvedValue(done)
    const { result } = renderHook(() => useJob('j1'))
    await tick(0)
    expect(result.current.job?.status).toBe('running')
    await tick(limits.poll_interval_ms)
    await tick(limits.poll_interval_ms)
    expect(result.current.job?.status).toBe('done')
    const calls = getJob.mock.calls.length
    await tick(limits.poll_interval_ms * 5)
    expect(getJob.mock.calls.length).toBe(calls)
  })

  it('stops at error and exposes Job.error (RF1)', async () => {
    getJob.mockResolvedValue(jobError as unknown as Job)
    const { result } = renderHook(() => useJob('j1'))
    await tick(0)
    expect(result.current.job?.error).toBe("We couldn't read that file. Try a clearer photo.")
    await tick(limits.poll_interval_ms * 3)
    expect(getJob).toHaveBeenCalledTimes(1)
  })

  it('after 60 s of running shows stalled and stops; Retry resumes the same job (RF1)', async () => {
    getJob.mockResolvedValue(running)
    const { result } = renderHook(() => useJob('j1'))
    await tick(0)
    expect(result.current.stalled).toBe(false)
    await tick(STALL_MS + limits.poll_interval_ms)
    expect(STALL_MS).toBe(limits.stall_after_ms)
    expect(limits.stall_after_ms).toBe(60_000)
    expect(result.current.stalled).toBe(true)
    const calls = getJob.mock.calls.length
    await tick(limits.poll_interval_ms * 5)
    expect(getJob.mock.calls.length).toBe(calls)

    getJob.mockResolvedValue(done)
    await act(async () => result.current.retry())
    await tick(0)
    expect(result.current.stalled).toBe(false)
    expect(result.current.job?.status).toBe('done')
    expect(getJob.mock.calls.every(([id]) => id === 'j1')).toBe(true)
  })

  it('on visibilitychange to visible fetches the final state at once (RF5)', async () => {
    getJob.mockResolvedValue(running)
    const { result } = renderHook(() => useJob('j1'))
    await tick(0)
    // tab sleeps past the stall window: polling has stopped
    await tick(STALL_MS + 5000)
    expect(result.current.stalled).toBe(true)
    getJob.mockResolvedValue(done)
    await act(async () => {
      Object.defineProperty(document, 'visibilityState', { configurable: true, value: 'visible' })
      document.dispatchEvent(new Event('visibilitychange'))
    })
    await tick(0)
    expect(result.current.job?.status).toBe('done')
    expect(result.current.stalled).toBe(false)
  })

  it('reports a failure instead of spinning when getJob keeps throwing', async () => {
    getJob.mockRejectedValue(new Error('Job not found'))
    const { result } = renderHook(() => useJob('gone'))
    await tick(limits.poll_interval_ms * 5)
    expect(result.current.failed).toBe('Job not found')
  })

  it('uses an initial job without fetching (share view)', async () => {
    const { result } = renderHook(() => useJob('t', done))
    await tick(limits.poll_interval_ms * 2)
    expect(result.current.job?.status).toBe('done')
    expect(getJob).not.toHaveBeenCalled()
  })
})
