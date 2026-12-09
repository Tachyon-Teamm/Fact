import type { Job } from '@/api/types'

/** True when an answer has something to show in the Sources panel. */
export const hasSources = (j: Job | null | undefined) =>
  !!j?.result &&
  (j.result.verdicts.some((v) => v.citations.length + v.context_sources.length > 0) ||
    j.result.charges.some((f) => f.checks.some((c) => c.ref)))
