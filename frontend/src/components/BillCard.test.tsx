import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import bill from '@fixtures/job_done_bill.json'
import type { ChargeFinding, CheckResult, Job } from '@/api/types'

const draftComplaint = vi.fn()
vi.mock('@/api/client', () => ({ draftComplaint: (...a: unknown[]) => draftComplaint(...a) }))
const { BillCard } = await import('./BillCard')

const result = (bill as unknown as Job).result!

describe('BillCard (job_done_bill.json)', () => {
  it('renders the line, its status chip and the next step', () => {
    render(<BillCard result={result} jobId="sample-2" />)
    expect(screen.getByText("[SAMPLE] Paracetamol 650 Tab 15's")).toBeInTheDocument()
    expect(screen.getByTestId('charge-chip-1')).toHaveTextContent('CANNOT VERIFY')
    expect(screen.getByText('[SAMPLE] No official price loaded yet.')).toBeInTheDocument()
    expect(screen.getByText('₹3.00')).toBeInTheDocument()
  })
  it('never shows the pharmacy name', () => {
    render(<BillCard result={result} jobId="sample-2" />)
    expect(screen.queryByText(/\[SAMPLE\] Pharmacy/)).toBeNull()
  })
})

// test-only lines covering OVERCHARGED and FAIR
const base: ChargeFinding = result.charges[0]
const over: ChargeFinding = {
  ...base,
  line_no: 2,
  name_raw: 'Azithromycin 500 Tab',
  billed_unit: 32,
  checks: [
    {
      status: 'OVER_CEILING',
      ref: { type: 'ceiling', value: 22.5, source_url: 'https://nppa.gov.in/ceiling.pdf', as_of: '2026-04-01' },
      amount: 47.5,
    },
  ],
  status: 'OVER_CEILING',
  user_verdict: 'OVERCHARGED',
  overcharge_amount: 47.5,
  cheaper_alternative: { name: 'Jan Aushadhi Azithromycin 500', unit_price: 9.1, saving: 22.9 },
  next_step: { code: 'REFUND_THEN_NPPA', params: { amount: 47.5 }, text: 'Ask the pharmacy for a refund of ₹47.5. If refused, complain to NPPA.' },
}
const fair: ChargeFinding = { ...base, line_no: 3, name_raw: 'Cetirizine 10 Tab', user_verdict: 'FAIR', status: 'FAIR' }
const multi: CheckResult = { ...result, charges: [over, fair] }

describe('BillCard with OVERCHARGED and FAIR lines', () => {
  beforeEach(() => draftComplaint.mockReset())

  it('shows chips, overcharge, official ref with as-of, and the cheaper alternative', () => {
    render(<BillCard result={multi} jobId="j9" />)
    expect(screen.getByTestId('charge-chip-2')).toHaveTextContent('OVERCHARGED')
    expect(screen.getByTestId('charge-chip-3')).toHaveTextContent('FAIR')
    const row = screen.getByTestId('charge-row-2')
    expect(within(row).getByText('₹47.50')).toBeInTheDocument()
    expect(within(row).getByText('₹22.50')).toBeInTheDocument()
    expect(within(row).getByText(/as of 2026-04-01/)).toBeInTheDocument()
    expect(within(row).getByText(/Jan Aushadhi Azithromycin 500/)).toBeInTheDocument()
  })

  it('Draft complaint opens a dialog with the backend draft, Copy and the portal link', async () => {
    draftComplaint.mockResolvedValue({
      draft_md: '**To:** NPPA\n\nI was overcharged ₹47.50.',
      authority: 'NPPA',
      portal_url: 'https://pharmasahi.example/',
    })
    render(<BillCard result={multi} jobId="j9" />)
    await userEvent.click(within(screen.getByTestId('charge-row-2')).getByRole('button', { name: 'Draft complaint' }))
    expect(draftComplaint).toHaveBeenCalledWith('j9', 2)
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText('To:')).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: /Copy/ })).toBeInTheDocument()
    expect(within(dialog).getByRole('link', { name: /Open portal/ })).toHaveAttribute('href', 'https://pharmasahi.example/')
  })

  it('read-only (share view) has no Draft complaint', () => {
    render(<BillCard result={multi} jobId="t" readOnly />)
    expect(screen.queryByRole('button', { name: 'Draft complaint' })).toBeNull()
  })
})
