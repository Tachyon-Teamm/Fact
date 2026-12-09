import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import claims from '@fixtures/job_done_claims.json'
import type { Job, Verdict } from '@/api/types'
import { VerdictCard } from './VerdictCard'

const verdict = (claims as unknown as Job).result!.verdicts[0]

describe('VerdictCard (job_done_claims.json)', () => {
  it('renders the badge, span, claim, [1] and the next step', () => {
    render(<VerdictCard verdict={verdict} />)
    expect(screen.getByTestId('verdict-badge')).toHaveTextContent('FALSE')
    expect(screen.getByText(/Government is giving Rs 5000 to every woman/)).toBeInTheDocument()
    expect(screen.getByText('The Government of India gives Rs 5000 to every woman.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /\[1\]/ })).toBeInTheDocument()
    expect(screen.getByText("Don't share this forward. Report it to PIB Fact Check.")).toBeInTheDocument()
    expect(screen.getByText('1 official source refutes · 0 support · 0 fact-checkers (context)')).toBeInTheDocument()
    expect(screen.getByText('Confidence 0.27')).toBeInTheDocument()
  })

  it('a citation chip reports its number', async () => {
    const onCite = vi.fn()
    render(<VerdictCard verdict={verdict} onCite={onCite} />)
    await userEvent.click(screen.getByRole('button', { name: /\[1\]/ }))
    expect(onCite).toHaveBeenCalledWith(1)
  })

  it('"How we checked" opens the trace: queries, counts, kept and rejected with reasons, scores', async () => {
    render(<VerdictCard verdict={verdict} />)
    await userEvent.click(screen.getByRole('button', { name: /How we checked/ }))
    const trace = screen.getByTestId('trace')
    expect(within(trace).getByText('PIB fact check Rs 5000 women')).toBeInTheDocument()
    expect(within(trace).getByText('corpus')).toBeInTheDocument()
    expect(within(trace).getByText('30')).toBeInTheDocument()
    expect(within(trace).getByText('https://example-blog.com/post')).toBeInTheDocument()
    expect(within(trace).getByText('not_allowlisted')).toBeInTheDocument()
    expect(within(trace).getByText('S_ref')).toBeInTheDocument()
  })

  it('hides the next-step box when the backend sent no text', () => {
    render(<VerdictCard verdict={{ ...verdict, next_step: { code: 'X', params: {}, text: '' } }} />)
    expect(screen.queryByTestId('next-step')).toBeNull()
  })
})

describe('VerdictCard with 0 citations (RF4)', () => {
  // test-only fixture: a CANNOT_VERIFY verdict with no citations
  const cannot: Verdict = {
    ...verdict,
    label: 'CANNOT_VERIFY',
    confidence: 0,
    citations: [],
    context_sources: [],
    next_step: { code: 'CANNOT_VERIFY_TIPS', params: {}, text: "We couldn't find an official source that settles this." },
    trace: {
      queries: ['5G towers spread virus', 'WHO 5G covid'],
      searched: { corpus: 24, web: 9, factcheck: 0 },
      kept: [],
      rejected: [{ url: 'https://blog.example/5g', reason: 'not_allowlisted' }],
      scores: {},
    },
  }

  it('shows "What we searched" from the trace instead of an empty sources area', () => {
    render(<VerdictCard verdict={cannot} />)
    expect(screen.getByTestId('verdict-badge')).toHaveTextContent('CANNOT VERIFY')
    const box = screen.getByTestId('what-we-searched')
    expect(within(box).getByText('What we searched')).toBeInTheDocument()
    expect(within(box).getByText('5G towers spread virus')).toBeInTheDocument()
    expect(within(box).getByText(/24 corpus/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /\[1\]/ })).toBeNull()
  })
})
