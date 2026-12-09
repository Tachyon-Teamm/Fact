import { CircleCheck, CircleQuestionMark, CircleX, TriangleAlert, type LucideIcon } from 'lucide-react'
import type { ChargeVerdict, ClaimLabel } from '@/api/types'
import { chargeWord, labelWord } from '@/lib/format'
import { cn } from '@/lib/utils'

type Tone = 'false' | 'true' | 'warn' | 'unknown'

const TONE: Record<Tone, { cls: string; Icon: LucideIcon }> = {
  false: { cls: 'bg-v-false-soft text-v-false border-v-false/20', Icon: CircleX },
  true: { cls: 'bg-v-true-soft text-v-true border-v-true/20', Icon: CircleCheck },
  warn: { cls: 'bg-v-warn-soft text-v-warn border-v-warn/20', Icon: TriangleAlert },
  unknown: { cls: 'bg-v-unknown-soft text-v-unknown border-v-unknown/15', Icon: CircleQuestionMark },
}

const LABEL_TONE: Record<ClaimLabel, Tone> = { FALSE: 'false', TRUE: 'true', MISLEADING: 'warn', CANNOT_VERIFY: 'unknown' }
const CHARGE_TONE: Record<ChargeVerdict, Tone> = { OVERCHARGED: 'false', FAIR: 'true', CANNOT_VERIFY: 'unknown' }

interface Props {
  size?: 'sm' | 'md'
  className?: string
  'data-testid'?: string
}

function Chip({ tone, word, size = 'md', className, ...rest }: Props & { tone: Tone; word: string }) {
  const { cls, Icon } = TONE[tone]
  return (
    <span
      {...rest}
      className={cn(
        'inline-flex shrink-0 items-center gap-1.5 rounded-md border font-semibold tracking-wide whitespace-nowrap',
        size === 'md' ? 'px-2.5 py-1 text-[13px]' : 'px-2 py-0.5 text-xs',
        cls,
        className,
      )}
    >
      <Icon aria-hidden className={size === 'md' ? 'size-4' : 'size-3.5'} strokeWidth={2.25} />
      {word}
    </span>
  )
}

export const VerdictBadge = ({ label, ...p }: Props & { label: ClaimLabel }) => (
  <Chip tone={LABEL_TONE[label] ?? 'unknown'} word={labelWord(label)} {...p} />
)

export const ChargeChip = ({ verdict, ...p }: Props & { verdict: ChargeVerdict }) => (
  <Chip tone={CHARGE_TONE[verdict] ?? 'unknown'} word={chargeWord(verdict)} size="sm" {...p} />
)
