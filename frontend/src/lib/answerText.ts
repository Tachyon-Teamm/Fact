import type { Job } from '@/api/types'
import { chargeWord, formatINR, labelWord } from './format'

/** Plain-text copy of an answer, built only from the backend's data. */
export function answerText(job: Job): string {
  const r = job.result
  if (!r) return ''
  const parts = r.verdicts.map((v) =>
    [
      `${labelWord(v.label)}: ${v.claim.text}`,
      v.next_step.text,
      ...v.citations.map((c) => `[${c.n}] ${c.publisher}: "${c.quote}" ${c.deep_link || c.url}`),
    ]
      .filter(Boolean)
      .join('\n'),
  )
  const lines = r.charges.map((f) =>
    [
      `${chargeWord(f.user_verdict)}: ${f.name_raw}${f.overcharge_amount != null ? ` (${formatINR(f.overcharge_amount)})` : ''}`,
      f.next_step.text,
    ]
      .filter(Boolean)
      .join('\n'),
  )
  return [...parts, ...lines].join('\n\n')
}
