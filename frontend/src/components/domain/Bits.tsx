import { cn } from '../../lib/cn'
import { formatMoney, OUTCOME_LABELS, EXCEPTION_LABELS } from '../../lib/format'
import { Badge } from '../ui/Badge'
import { Copy, Check } from 'lucide-react'
import { useState } from 'react'

export function MoneyValue({
  minor,
  currency,
  className,
}: {
  minor: number | null | undefined
  currency?: string
  className?: string
}) {
  if (minor === null || minor === undefined)
    return <span className="text-text-3">—</span>
  return (
    <span className={cn('font-mono text-[13px] tabular-nums', className)}>
      {formatMoney(minor, currency)}
    </span>
  )
}

export function RefChip({
  value,
  className,
}: {
  value: string
  className?: string
}) {
  const [copied, setCopied] = useState(false)
  return (
    <button
      type="button"
      title="Click to copy"
      onClick={(e) => {
        e.stopPropagation()
        navigator.clipboard.writeText(value)
        setCopied(true)
        setTimeout(() => setCopied(false), 1200)
      }}
      className={cn(
        'inline-flex items-center gap-1.5 font-mono text-xs text-text-2 ' +
          'hover:text-text-1 transition-colors',
        className,
      )}
    >
      {value}
      {copied ? (
        <Check size={11} className="text-matched" />
      ) : (
        <Copy size={11} className="opacity-0 group-hover:opacity-60 transition-opacity" />
      )}
    </button>
  )
}

const outcomeTone: Record<string, 'matched' | 'warn' | 'danger' | 'neutral'> = {
  exact_match: 'matched',
  fee_adjusted_match: 'matched',
  group_match: 'matched',
  mismatch: 'danger',
  potential_match: 'warn',
  partial_match: 'warn',
}

export function OutcomeBadge({ outcome }: { outcome: string }) {
  return (
    <Badge tone={outcomeTone[outcome] ?? 'neutral'}>
      {OUTCOME_LABELS[outcome] ?? outcome.replaceAll('_', ' ')}
    </Badge>
  )
}

const statusTone: Record<string, 'matched' | 'warn' | 'danger' | 'neutral' | 'internal'> = {
  open: 'warn',
  investigating: 'internal',
  escalated: 'danger',
  resolved: 'matched',
  accepted: 'matched',
  completed: 'matched',
  completed_with_errors: 'warn',
  pending: 'neutral',
  running: 'internal',
  processing: 'internal',
  failed: 'danger',
  closed: 'matched',
  review_pending: 'warn',
  reopened: 'warn',
}

export function StatusPill({ status }: { status: string }) {
  const label = status.replaceAll('_', ' ')
  const dot =
    status === 'running' || status === 'processing' || status === 'pending'
      ? 'animate-pulse'
      : ''
  return (
    <Badge tone={statusTone[status] ?? 'neutral'}>
      <span
        className={cn(
          'size-1.5 rounded-full bg-current',
          dot,
        )}
      />
      {label}
    </Badge>
  )
}

const severityColors: Record<string, string> = {
  low: 'var(--warn)',
  medium: 'var(--warn)',
  high: 'var(--danger)',
  critical: 'var(--danger)',
}

export function SeverityDot({ severity }: { severity: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-xs text-text-2">
      <span
        className="size-2 rounded-full"
        style={{ background: severityColors[severity] ?? 'var(--text-3)' }}
      />
      {severity}
    </span>
  )
}

export function ExceptionTypeBadge({ type }: { type: string }) {
  const tone = type.startsWith('duplicate')
    ? 'provider'
    : type === 'potential_match'
      ? 'warn'
      : type.includes('mismatch') || type.includes('discrepancy')
        ? 'danger'
        : 'neutral'
  return <Badge tone={tone}>{EXCEPTION_LABELS[type] ?? type.replaceAll('_', ' ')}</Badge>
}
