import { describe, expect, it } from 'vitest'
import claims from '@fixtures/job_done_claims.json'
import type { Job, Verdict } from '@/api/types'
import { chargeWord, evidenceCounts, evidenceLine, formatDate, formatINR, labelWord } from './format'

const verdict = (claims as unknown as Job).result!.verdicts[0]

describe('labelWord', () => {
  it('maps claim labels to fixed badge words', () => {
    expect(labelWord('FALSE')).toBe('FALSE')
    expect(labelWord('TRUE')).toBe('TRUE')
    expect(labelWord('MISLEADING')).toBe('MISLEADING')
    expect(labelWord('CANNOT_VERIFY')).toBe('CANNOT VERIFY')
  })
  it('maps charge verdicts to fixed words', () => {
    expect(chargeWord('OVERCHARGED')).toBe('OVERCHARGED')
    expect(chargeWord('FAIR')).toBe('FAIR')
    expect(chargeWord('CANNOT_VERIFY')).toBe('CANNOT VERIFY')
  })
})

describe('evidence map', () => {
  it('counts refuting and supporting citations and context sources', () => {
    const v: Verdict = {
      ...verdict,
      citations: [
        { ...verdict.citations[0], n: 1, stance: 'REFUTES' },
        { ...verdict.citations[0], n: 2, stance: 'REFUTES' },
        { ...verdict.citations[0], n: 3, stance: 'SUPPORTS' },
        { ...verdict.citations[0], n: 4, stance: 'NOT_ENOUGH_INFO' },
      ],
      context_sources: [{ ...verdict.citations[0], n: 5, tier: 'CTX' }],
    }
    expect(evidenceCounts(v)).toEqual({ refutes: 2, supports: 1, context: 1 })
    expect(evidenceLine(v)).toBe('2 official sources refute · 1 supports · 1 fact-checker (context)')
  })
  it('uses singular and zero forms from the fixture', () => {
    expect(evidenceLine(verdict)).toBe('1 official source refutes · 0 support · 0 fact-checkers (context)')
  })
})

describe('formatting', () => {
  it('formats dates in en-IN, India time', () => {
    expect(formatDate('2026-12-10T00:00:00Z')).toBe('10 Dec 2026')
    expect(formatDate(null)).toBe('')
  })
  it('formats rupees in en-IN', () => {
    expect(formatINR(1234.5)).toBe('₹1,234.50')
  })
})
