import { cn } from '../../lib/cn'
import type { EvidenceCheck, MatchEvidence } from '../../lib/types'
import { Check, X } from 'lucide-react'
import { Badge } from '../ui/Badge'

function renderVal(v: unknown): string {
  if (v === null || v === undefined) return '—'
  if (typeof v === 'object') return JSON.stringify(v)
  return String(v)
}

function isNumeric(v: unknown): boolean {
  return typeof v === 'number' || (typeof v === 'string' && v !== '' && !isNaN(Number(v)))
}

function Row({ check }: { check: EvidenceCheck }) {
  return (
    <tr className="border-b border-border last:border-0">
      <td className="py-2 pr-4 font-mono text-xs text-text-2">{check.field}</td>
      <td className={cn('py-2 pr-4 text-xs', isNumeric(check.expected) && 'font-mono tabular-nums text-internal')}>
        {renderVal(check.expected)}
      </td>
      <td className={cn('py-2 pr-4 text-xs', isNumeric(check.observed) && 'font-mono tabular-nums text-provider')}>
        {renderVal(check.observed)}
      </td>
      <td className="py-2">
        {check.passed ? (
          <Check size={14} className="text-matched" />
        ) : (
          <X size={14} className="text-danger" />
        )}
      </td>
    </tr>
  )
}

export function EvidenceTable({ evidence }: { evidence?: MatchEvidence }) {
  if (!evidence) {
    return <p className="text-sm text-text-3">No evidence recorded.</p>
  }
  const checks = evidence.checks ?? []
  const meta = Object.entries(evidence).filter(
    ([k]) => !['checks'].includes(k),
  )
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        {meta.map(([k, v]) => (
          <Badge key={k} tone="neutral" className="font-mono">
            {k}={renderVal(v)}
          </Badge>
        ))}
      </div>
      {checks.length > 0 && (
        <table className="w-full">
          <thead>
            <tr className="border-b border-border text-left text-[11px] uppercase tracking-wider text-text-3">
              <th className="pb-2 pr-4 font-medium">Field</th>
              <th className="pb-2 pr-4 font-medium text-internal">Expected</th>
              <th className="pb-2 pr-4 font-medium text-provider">Observed</th>
              <th className="pb-2 font-medium" />
            </tr>
          </thead>
          <tbody>
            {checks.map((c, i) => (
              <Row key={i} check={c} />
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}
