import claimsFixture from '@fixtures/job_done_claims.json'
import billFixture from '@fixtures/job_done_bill.json'
import type { CheckRequest, ComplaintDraft, Job, PresignedUpload, Step } from './types'

const REVEAL_MS = 3000

// The done fixtures carry only 2 steps; use a fuller sequence so the live checklist has something to animate.
const CLAIM_STEPS: Step[] = [
  { name: 'reading', detail: 'Reading your input', done: false },
  { name: 'finding_claims', detail: 'Finding the claims', done: false },
  { name: 'searching', detail: 'Searching official sources', done: false },
  { name: 'ranking', detail: 'Ranking the evidence', done: false },
  { name: 'checking_quotes', detail: 'Checking every quote', done: false },
  { name: 'scoring', detail: 'Scoring', done: false },
]
const BILL_STEPS: Step[] = [
  { name: 'reading', detail: 'Reading your bill', done: false },
  { name: 'pricing', detail: 'Comparing with official prices', done: false },
  { name: 'scoring', detail: 'Scoring', done: false },
]

interface FakeJob {
  startedAt: number
  isBill: boolean
}
const jobs = new Map<string, FakeJob>()
let seq = 0

export function fixtureCreateCheck(body: CheckRequest): { job_id: string } {
  const job_id = `fixture-${++seq}`
  const isBill = !!body.upload_key || !!body.content_type?.startsWith('image/')
  jobs.set(job_id, { startedAt: Date.now(), isBill })
  return { job_id }
}

export function fixtureGetJob(id: string): Job {
  const j = jobs.get(id)
  if (!j) throw new Error('Job not found')
  const done = (j.isBill ? billFixture : claimsFixture) as unknown as Job
  const elapsed = Date.now() - j.startedAt
  if (elapsed >= REVEAL_MS) return { ...done, job_id: id }
  const all = j.isBill ? BILL_STEPS : CLAIM_STEPS
  const shown = Math.min(all.length, Math.max(1, Math.ceil((elapsed / REVEAL_MS) * all.length)))
  const steps = all.slice(0, shown).map((s, i) => ({ ...s, done: i < shown - 1 }))
  return { job_id: id, status: 'running', steps, result: null, error: null }
}

export function fixtureUploadUrl(file: File): PresignedUpload {
  return {
    upload_key: `uploads/fixture/${file.name}`,
    url: 'about:blank',
    fields: {},
  }
}

export function fixtureShare(job_id: string): { share_url: string } {
  return { share_url: `${window.location.origin}/s/fixture-${job_id}` }
}

export function fixtureComplaint(): ComplaintDraft {
  return {
    draft_md:
      '**To:** The Grievance Officer\n\nI was charged above the official ceiling price for a medicine. Please look into this.',
    authority: 'NPPA',
    portal_url: 'https://www.nppaindia.nic.in/',
  }
}

export function fixtureSharedJob(token: string): Job {
  return { ...(claimsFixture as unknown as Job), job_id: token }
}
