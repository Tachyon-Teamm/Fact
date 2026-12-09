import { useState, type ReactNode } from 'react'
import type { ChargeFinding, CheckResult, OfficialRef } from '@/api/types'
import { Button } from '@/components/ui/button'
import { formatINR, hostOf } from '@/lib/format'
import { ComplaintDialog } from './ComplaintDialog'
import { ChargeChip } from './VerdictBadge'

interface Props {
  result: CheckResult
  jobId: string
  readOnly?: boolean
}

const REF_TYPE: Record<OfficialRef['type'], string> = {
  ceiling: 'Ceiling price',
  mrp: 'MRP',
  median_mrp: 'Typical MRP',
  gst_rate: 'GST rate',
}

interface Alt {
  name: string
  unit_price: number
  saving: number
}
const isAlt = (a: unknown): a is Alt =>
  !!a && typeof a === 'object' && typeof (a as Alt).name === 'string' && typeof (a as Alt).unit_price === 'number'

const officialRef = (f: ChargeFinding) => f.checks.find((c) => c.ref)?.ref ?? null
const DASH = <span className="text-muted-foreground">—</span>

// a table once the card is wide enough (container query), stacked label/value rows below that
const COLS = '@xl:grid @xl:grid-cols-[minmax(0,2fr)_5.5rem_minmax(0,1.6fr)_6rem_minmax(0,1.4fr)] @xl:gap-x-3'

function Cell({ label, children, className = '' }: { label: string; children: ReactNode; className?: string }) {
  return (
    <div role="cell" className={`flex min-w-0 justify-between gap-4 @xl:block ${className}`}>
      <span className="shrink-0 text-[13px] text-muted-foreground @xl:sr-only">{label}</span>
      <span className="min-w-0 text-right break-words @xl:text-left">{children}</span>
    </div>
  )
}

function Line({ f, onComplain }: { f: ChargeFinding; onComplain?: (line: number) => void }) {
  const ref = officialRef(f)
  const alt = isAlt(f.cheaper_alternative) ? f.cheaper_alternative : null
  return (
    <div role="row" data-testid={`charge-row-${f.line_no}`} className="border-t py-3.5 first:border-t-0 @xl:py-3">
      <div className={`space-y-2 text-[14px] leading-5 @xl:space-y-0 ${COLS} @xl:items-start`}>
        <div role="cell" className="flex min-w-0 items-start justify-between gap-3 @xl:block">
          <span className="min-w-0 font-medium break-words @xl:block">{f.name_raw}</span>
          <ChargeChip verdict={f.user_verdict} data-testid={`charge-chip-${f.line_no}`} className="@xl:mt-1.5" />
        </div>
        <Cell label="Billed per unit">{f.billed_unit != null ? formatINR(f.billed_unit) : DASH}</Cell>
        <Cell label="Official reference">
          {ref ? (
            <>
              <span className="tabular-nums">{ref.type === 'gst_rate' ? `${ref.value}%` : formatINR(ref.value)}</span>{' '}
              <span className="text-muted-foreground">{REF_TYPE[ref.type]}</span>
              <span className="block text-[13px] text-muted-foreground">
                <a href={ref.source_url} target="_blank" rel="noopener noreferrer" className="text-primary underline">
                  {hostOf(ref.source_url)}
                </a>
, <span className="whitespace-nowrap">as of {ref.as_of}</span>
              </span>
            </>
          ) : (
            DASH
          )}
        </Cell>
        <Cell label="Overcharge">
          {f.overcharge_amount != null ? (
            <span className="font-semibold text-v-false tabular-nums">{formatINR(f.overcharge_amount)}</span>
          ) : (
            DASH
          )}
        </Cell>
        <Cell label="Cheaper alternative">
          {alt ? (
            <>
              {alt.name}
              <span className="block text-[13px] text-muted-foreground tabular-nums">
                {formatINR(alt.unit_price)} per unit, save {formatINR(alt.saving)}
              </span>
            </>
          ) : (
            DASH
          )}
        </Cell>
      </div>
      {(f.next_step.text || (onComplain && f.user_verdict === 'OVERCHARGED')) && (
        <div className="mt-2.5 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          {f.next_step.text ? (
            <p className="min-w-0 text-[14px] leading-5 text-foreground/85 [overflow-wrap:anywhere]">{f.next_step.text}</p>
          ) : (
            <span />
          )}
          {onComplain && f.user_verdict === 'OVERCHARGED' && (
            <Button variant="outline" size="sm" className="min-h-10 shrink-0 sm:min-h-8" onClick={() => onComplain(f.line_no)}>
              Draft complaint
            </Button>
          )}
        </div>
      )}
    </div>
  )
}

/** One row per bill line: medicine, billed per unit, official ref, status, overcharge, cheaper alternative. */
export function BillCard({ result, jobId, readOnly }: Props) {
  const [complainLine, setComplainLine] = useState<number | null>(null)
  const meta = result.bill_meta
  const where = [meta?.city, meta?.state].filter(Boolean).join(', ')
  return (
    <article className="@container min-w-0 rounded-lg border bg-card px-4 py-4 sm:px-5" aria-label="Pharmacy bill check">
      <header className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h3 className="text-[15px] font-semibold">Pharmacy bill</h3>
        <p className="text-[13px] text-muted-foreground">
          {[`${result.charges.length} ${result.charges.length === 1 ? 'line' : 'lines'} checked`, where, meta?.bill_date]
            .filter(Boolean)
            .join(', ')}
        </p>
      </header>
      <div role="table" aria-label="Bill lines" className="mt-3">
        <div role="row" className={`hidden border-b pb-2 text-[13px] text-muted-foreground ${COLS}`}>
          {['Medicine', 'Billed / unit', 'Official reference', 'Overcharge', 'Cheaper alternative'].map((h) => (
            <span key={h} role="columnheader">
              {h}
            </span>
          ))}
        </div>
        {result.charges.map((f) => (
          <Line key={f.line_no} f={f} onComplain={readOnly ? undefined : setComplainLine} />
        ))}
      </div>
      {!readOnly && <ComplaintDialog key={complainLine ?? 'none'} jobId={jobId} lineNo={complainLine} onClose={() => setComplainLine(null)} />}
    </article>
  )
}
