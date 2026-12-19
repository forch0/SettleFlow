import { useMemo, useState } from 'react'
import type {
  ReconciliationMatch,
  Transaction,
} from '../../lib/types'
import { cn } from '../../lib/cn'
import { formatMoney } from '../../lib/format'
import { Badge } from '../ui/Badge'

/** Two-lane bipartite visualization: internal records left (cyan),
 * provider records right (violet), bezier edges colored by outcome. */

const ROW_H = 34
const LANE_X = 200
const PAD = 16

const OUTCOME_COLORS: Record<string, string> = {
  exact_match: 'var(--matched)',
  fee_adjusted_match: 'var(--matched)',
  group_match: 'var(--matched)',
  potential_match: 'var(--warn)',
  mismatch: 'var(--danger)',
  partial_match: 'var(--warn)',
}

interface Props {
  matches: ReconciliationMatch[]
  internal: Transaction[]
  provider: Transaction[]
  onSelect: (m: ReconciliationMatch) => void
}

export function MatchExplorer({ matches, internal, provider, onSelect }: Props) {
  const [hidden, setHidden] = useState<Set<string>>(new Set(['exact_match']))
  const [hovered, setHovered] = useState<string | null>(null)

  const outcomes = useMemo(
    () => [...new Set(matches.map((m) => m.outcome))],
    [matches],
  )

  const visible = useMemo(
    () => matches.filter((m) => !hidden.has(m.outcome)),
    [matches, hidden],
  )

  // which txn ids participate in visible matches
  const usedIds = useMemo(() => {
    const s = new Set<string>()
    visible.forEach((m) => m.items.forEach((i) => s.add(i.transaction_id)))
    return s
  }, [visible])

  const { left, right } = useMemo(() => {
    const inMatch = (id: string) =>
      matches.some((m) => m.items.some((i) => i.transaction_id === id))
    const sortSide = (list: Transaction[]) =>
      [...list].sort((a, b) => {
        if (inMatch(a.id) !== inMatch(b.id)) return inMatch(a.id) ? -1 : 1
        return a.external_reference.localeCompare(b.external_reference)
      })
    return { left: sortSide(internal), right: sortSide(provider) }
  }, [internal, provider, matches])

  const positions = useMemo(() => {
    const m = new Map<string, number>()
    left.forEach((t, i) => m.set(t.id, i))
    right.forEach((t, i) => m.set(t.id, i))
    return m
  }, [left, right])

  const height = Math.max(left.length, right.length) * ROW_H + PAD * 2
  const width = 900
  const rightX = width - LANE_X

  const toggle = (o: string) => {
    setHidden((h) => {
      const n = new Set(h)
      if (n.has(o)) n.delete(o)
      else n.add(o)
      return n
    })
  }

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <span className="text-xs text-text-3">Show:</span>
        {outcomes.map((o) => (
          <button
            key={o}
            onClick={() => toggle(o)}
            className={cn(
              'transition-opacity duration-150',
              hidden.has(o) && 'opacity-40',
            )}
          >
            <Badge
              tone={
                o === 'potential_match'
                  ? 'warn'
                  : o === 'mismatch'
                    ? 'danger'
                    : 'matched'
              }
            >
              {o.replaceAll('_', ' ')}
            </Badge>
          </button>
        ))}
        <span className="ml-auto text-xs text-text-3">
          {visible.length} edges · {internal.length + provider.length} records
        </span>
      </div>

      <div className="max-h-[560px] overflow-y-auto rounded-[10px] border border-border bg-surface-1">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          width="100%"
          style={{ minHeight: Math.min(height, 560) }}
          preserveAspectRatio="xMidYMin meet"
          className="block"
        >
          {/* edges */}
          {visible.map((m) => {
            const internals = m.items.filter((i) => i.record_role === 'internal')
            const providers = m.items.filter((i) => i.record_role === 'provider')
            const edges: [number, number][] = []
            internals.forEach((i) =>
              providers.forEach((p) => {
                const li = positions.get(i.transaction_id)
                const ri = positions.get(p.transaction_id)
                if (li !== undefined && ri !== undefined)
                  edges.push([li, ri])
              }),
            )
            return edges.map(([li, ri], k) => {
              const y1 = PAD + li * ROW_H + ROW_H / 2
              const y2 = PAD + ri * ROW_H + ROW_H / 2
              const mx = (LANE_X + rightX) / 2
              const active = hovered === m.id
              return (
                <path
                  key={`${m.id}-${k}`}
                  d={`M ${LANE_X + 10} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${rightX - 10} ${y2}`}
                  fill="none"
                  stroke={OUTCOME_COLORS[m.outcome] ?? 'var(--text-3)'}
                  strokeWidth={active ? 2.5 : 1.4}
                  strokeDasharray={m.outcome === 'potential_match' ? '5 4' : 'none'}
                  opacity={hovered && !active ? 0.15 : 0.8}
                  className="cursor-pointer transition-all duration-150"
                  onMouseEnter={() => setHovered(m.id)}
                  onMouseLeave={() => setHovered(null)}
                  onClick={() => onSelect(m)}
                />
              )
            })
          })}

          {/* left lane (internal) */}
          {left.map((t, i) => {
            const y = PAD + i * ROW_H + ROW_H / 2
            const used = usedIds.has(t.id)
            return (
              <g key={t.id} opacity={used ? 1 : 0.35}>
                <circle cx={LANE_X} cy={y} r={4} fill="var(--internal)" />
                <text
                  x={LANE_X - 12}
                  y={y + 3}
                  textAnchor="end"
                  className="fill-[var(--text-2)]"
                  fontSize={11}
                  fontFamily="var(--font-mono)"
                >
                  {t.external_reference}
                </text>
              </g>
            )
          })}

          {/* right lane (provider) */}
          {right.map((t, i) => {
            const y = PAD + i * ROW_H + ROW_H / 2
            const used = usedIds.has(t.id)
            return (
              <g key={t.id} opacity={used ? 1 : 0.35}>
                <circle cx={rightX} cy={y} r={4} fill="var(--provider)" />
                <text
                  x={rightX + 12}
                  y={y + 3}
                  className="fill-[var(--text-2)]"
                  fontSize={11}
                  fontFamily="var(--font-mono)"
                >
                  {t.external_reference} · {formatMoney(t.amount_minor, t.currency)}
                </text>
              </g>
            )
          })}

          {/* lane labels */}
          <text x={LANE_X} y={10} textAnchor="middle" fontSize={10}
            fill="var(--internal)" fontFamily="var(--font-mono)" opacity={0.7}>
            INTERNAL
          </text>
          <text x={rightX} y={10} textAnchor="middle" fontSize={10}
            fill="var(--provider)" fontFamily="var(--font-mono)" opacity={0.7}>
            PROVIDER
          </text>
        </svg>
      </div>
    </div>
  )
}
