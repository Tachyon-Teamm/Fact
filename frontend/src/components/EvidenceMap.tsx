import type { Verdict } from '@/api/types'
import { evidenceLine } from '@/lib/format'

/** "1 official source refutes · 0 support · 0 fact-checkers (context)", counted from the data. */
export function EvidenceMap({ verdict }: { verdict: Verdict }) {
  return (
    <p className="text-[13px] leading-5 text-muted-foreground">
      <span className="sr-only">Evidence: </span>
      {evidenceLine(verdict)}
    </p>
  )
}
