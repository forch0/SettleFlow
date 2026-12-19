import { cn } from '../../lib/cn'
import type { ReactNode } from 'react'

type Tone =
  | 'matched'
  | 'warn'
  | 'danger'
  | 'internal'
  | 'provider'
  | 'neutral'

const tones: Record<Tone, string> = {
  matched: 'bg-matched/15 text-matched border-matched/30',
  warn: 'bg-warn/15 text-warn border-warn/30',
  danger: 'bg-danger/15 text-danger border-danger/30',
  internal: 'bg-internal/15 text-internal border-internal/30',
  provider: 'bg-provider/15 text-provider border-provider/30',
  neutral: 'bg-surface-3 text-text-2 border-border-strong',
}

export function Badge({
  tone = 'neutral',
  className,
  children,
}: {
  tone?: Tone
  className?: string
  children: ReactNode
}) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 ' +
          'text-xs font-medium whitespace-nowrap transition-all duration-200',
        tones[tone],
        className,
      )}
    >
      {children}
    </span>
  )
}
