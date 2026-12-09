import type { ChargeVerdict, ClaimLabel, Verdict } from '@/api/types'

/** Fixed badge words. The only verdict words the UI ever shows; everything else comes from the data. */
const LABEL_WORDS: Record<ClaimLabel, string> = {
  FALSE: 'FALSE',
  TRUE: 'TRUE',
  MISLEADING: 'MISLEADING',
  CANNOT_VERIFY: 'CANNOT VERIFY',
}
const CHARGE_WORDS: Record<ChargeVerdict, string> = {
  OVERCHARGED: 'OVERCHARGED',
  FAIR: 'FAIR',
  CANNOT_VERIFY: 'CANNOT VERIFY',
}

export const labelWord = (l: ClaimLabel) => LABEL_WORDS[l] ?? 'CANNOT VERIFY'
export const chargeWord = (v: ChargeVerdict) => CHARGE_WORDS[v] ?? 'CANNOT VERIFY'

export function evidenceCounts(v: Verdict) {
  return {
    refutes: v.citations.filter((c) => c.stance === 'REFUTES').length,
    supports: v.citations.filter((c) => c.stance === 'SUPPORTS').length,
    context: v.context_sources.length,
  }
}

/** "3 official sources refute · 0 support · 2 fact-checkers (context)" (ENGINE §8.1). */
export function evidenceLine(v: Verdict): string {
  const { refutes, supports, context } = evidenceCounts(v)
  const ref = `${refutes} official ${refutes === 1 ? 'source refutes' : 'sources refute'}`
  const sup = `${supports} ${supports === 1 ? 'supports' : 'support'}`
  const ctx = `${context} ${context === 1 ? 'fact-checker' : 'fact-checkers'} (context)`
  return `${ref} · ${sup} · ${ctx}`
}

const dateFmt = new Intl.DateTimeFormat('en-IN', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  timeZone: 'Asia/Kolkata',
})
const dateTimeFmt = new Intl.DateTimeFormat('en-IN', {
  day: 'numeric',
  month: 'short',
  hour: 'numeric',
  minute: '2-digit',
  timeZone: 'Asia/Kolkata',
})

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return ''
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? iso : dateFmt.format(d)
}

export const formatDateTime = (ms: number) => dateTimeFmt.format(new Date(ms))

const inr = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' })
export const formatINR = (n: number) => inr.format(n)

export function hostOf(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}
