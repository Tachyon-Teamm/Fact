import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

describe('fixture-mode client', () => {
  beforeEach(() => {
    vi.stubEnv('VITE_USE_FIXTURES', '1')
    vi.resetModules()
    vi.useFakeTimers()
  })
  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllEnvs()
  })

  it('getJob reveals steps then returns done claims fixture', async () => {
    const { createCheck, getJob } = await import('./client')
    const { job_id } = await createCheck({ text: 'x', client_id: 'c' })
    const first = await getJob(job_id)
    expect(first.status).toBe('running')
    await vi.advanceTimersByTimeAsync(1500)
    const mid = await getJob(job_id)
    expect(mid.status).toBe('running')
    expect(mid.steps.length).toBeGreaterThan(first.steps.length)
    await vi.advanceTimersByTimeAsync(3500)
    const done = await getJob(job_id)
    expect(done.status).toBe('done')
    expect(done.result?.verdicts[0].label).toBe('FALSE')
  })

  it('uses the bill fixture when the request has an upload', async () => {
    const { createCheck, getJob } = await import('./client')
    const { job_id } = await createCheck({ upload_key: 'k', content_type: 'image/jpeg', client_id: 'c' })
    await vi.advanceTimersByTimeAsync(4000)
    const done = await getJob(job_id)
    expect(done.status).toBe('done')
    expect(done.result?.charges.length).toBeGreaterThan(0)
  })
})
