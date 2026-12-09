// Hand mirror of backend/common/models.py. Field names must stay identical.

export type ClaimLabel = 'TRUE' | 'FALSE' | 'MISLEADING' | 'CANNOT_VERIFY'
export type ChargeVerdict = 'OVERCHARGED' | 'FAIR' | 'CANNOT_VERIFY'
export type Stance = 'SUPPORTS' | 'REFUTES' | 'NOT_ENOUGH_INFO'
export type Confidence = 'high' | 'med' | 'low'
export type Tier = 'T1' | 'T1b' | 'CTX'
export type InputKind = 'text' | 'image' | 'pdf' | 'url' | 'youtube' | 'bill'
export type StepName =
  | 'reading'
  | 'finding_claims'
  | 'searching'
  | 'ranking'
  | 'checking_quotes'
  | 'scoring'
  | 'pricing'
export type ClaimType =
  | 'statistic'
  | 'scientific'
  | 'health'
  | 'scheme'
  | 'financial'
  | 'historical'
  | 'event'
  | 'quote'
  | 'other'

export interface CheckRequest {
  text?: string | null
  url?: string | null
  upload_key?: string | null
  content_type?: string | null
  client_id: string
}

export interface Step {
  name: StepName
  detail: string
  done: boolean
}

export interface Claim {
  claim_id: string
  text: string
  span: string
  claim_type: ClaimType
  entities: string[]
  start_s?: number | null
  page?: number | null
}

export interface NextStep {
  code: string
  params: Record<string, unknown>
  text: string
}

export interface Citation {
  n: number
  url: string
  deep_link: string
  domain: string
  publisher: string
  title: string
  quote: string
  published_at?: string | null
  stance: Stance
  tier: Tier
  snapshot_key?: string | null
}

export interface Trace {
  queries: string[]
  searched: Record<string, number>
  kept: Record<string, unknown>[]
  rejected: Record<string, unknown>[]
  scores: Record<string, number>
}

export interface Verdict {
  claim: Claim
  label: ClaimLabel
  confidence: number
  citations: Citation[]
  context_sources: Citation[]
  reason_codes: string[]
  next_step: NextStep
  trace: Trace
}

export interface BillMeta {
  pharmacy_name?: string | null
  gstin?: string | null
  city?: string | null
  pincode?: string | null
  state?: string | null
  bill_date?: string | null
}

export interface OfficialRef {
  type: 'ceiling' | 'mrp' | 'median_mrp' | 'gst_rate'
  value: number
  source_url: string
  as_of: string
  quote?: string | null
}

export interface ChargeCheck {
  status:
    | 'OVER_CEILING'
    | 'ABOVE_MRP'
    | 'WRONG_GST'
    | 'HIGHER_THAN_TYPICAL'
    | 'FAIR'
    | 'UNMATCHED'
    | 'UNSUPPORTED_REGION'
  ref?: OfficialRef | null
  amount?: number | null
}

export interface ChargeFinding {
  line_no: number
  name_raw: string
  matched_key?: string | null
  match_score: number
  region: string
  billed_unit?: number | null
  checks: ChargeCheck[]
  status: string
  user_verdict: ChargeVerdict
  overcharge_amount?: number | null
  cheaper_alternative?: { name: string; unit_price: number; saving: number } | Record<string, unknown> | null
  next_step: NextStep
}

export interface CheckResult {
  input_kind: InputKind
  title?: string | null
  verdicts: Verdict[]
  charges: ChargeFinding[]
  bill_meta?: BillMeta | null
  cost: Record<string, unknown>
}

export interface Job {
  job_id: string
  status: 'queued' | 'running' | 'done' | 'error'
  steps: Step[]
  result?: CheckResult | null
  error?: string | null
}

// API-only shapes (not in models.py)
export interface PresignedUpload {
  upload_key: string
  url: string
  fields: Record<string, string>
}

export interface ComplaintDraft {
  draft_md: string
  authority: string
  portal_url: string
}
