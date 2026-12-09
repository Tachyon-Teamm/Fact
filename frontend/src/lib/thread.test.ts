import { describe, expect, it } from 'vitest'
import { threadReducer, type ThreadItem } from './thread'

const item = (job_id: string): ThreadItem => ({ job_id, input: { text: 'hello' } })

describe('threadReducer', () => {
  it('adds an item per job_id and ignores duplicates (RF5)', () => {
    let s = threadReducer([], { type: 'add', item: item('a') })
    s = threadReducer(s, { type: 'add', item: item('a') })
    s = threadReducer(s, { type: 'add', item: item('b') })
    expect(s.map((i) => i.job_id)).toEqual(['a', 'b'])
  })
  it('replaces the thread when opening a past check', () => {
    const s = threadReducer([item('a'), item('b')], { type: 'open', item: item('c') })
    expect(s.map((i) => i.job_id)).toEqual(['c'])
  })
  it('clears for a new check', () => {
    expect(threadReducer([item('a')], { type: 'clear' })).toEqual([])
  })
})
