import { beforeEach, describe, expect, it } from 'vitest'
import { addHistory, loadHistory } from './history'

describe('history (localStorage)', () => {
  beforeEach(() => localStorage.clear())

  it('stores job_id, a short preview and the time, newest first', () => {
    addHistory({ job_id: 'a', preview: 'first', at: 1 })
    addHistory({ job_id: 'b', preview: 'x'.repeat(300), at: 2 })
    const h = loadHistory()
    expect(h.map((e) => e.job_id)).toEqual(['b', 'a'])
    expect(h[0].preview.length).toBeLessThanOrEqual(120)
  })

  it('dedupes by job_id', () => {
    addHistory({ job_id: 'a', preview: 'one', at: 1 })
    addHistory({ job_id: 'a', preview: 'one', at: 3 })
    expect(loadHistory()).toHaveLength(1)
  })

  it('survives corrupt storage', () => {
    localStorage.setItem('fact_history', '{nope')
    expect(loadHistory()).toEqual([])
  })
})
