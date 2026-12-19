import { useExceptions, useOverview, useRuns } from '../../lib/hooks'
import { Card, InteractiveCard } from '../../components/ui/Card'
import { Skeleton, EmptyState, PageHeader } from '../../components/ui/Feedback'
import { StatusPill } from '../../components/domain/Bits'
import { Link } from '@tanstack/react-router'
import { useEffect, useState } from 'react'

function AnimatedNumber({ value, suffix = '' }: { value: number; suffix?: string }) {
  const [display, setDisplay] = useState(0)
  useEffect(() => {
    const start = performance.now()
    const dur = 600
    let raf = 0
    const tick = (t: number) => {
      const p = Math.min(1, (t - start) / dur)
      const eased = 1 - Math.pow(1 - p, 3)
      setDisplay(Math.round(value * eased * 10) / 10)
      if (p < 1) raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [value])
  return (
    <span className="font-mono text-3xl font-semibold tabular-nums">
      {display.toLocaleString()}{suffix}
    </span>
  )
}

function Kpi({ label, value, suffix, sub }: { label: string; value: number; suffix?: string; sub?: string }) {
  return (
    <Card className="p-5">
      <p className="text-xs uppercase tracking-wider text-text-3">{label}</p>
      <p className="mt-2 text-text-1">
        <AnimatedNumber value={value} suffix={suffix} />
      </p>
      {sub && <p className="mt-1 text-xs text-text-3">{sub}</p>}
    </Card>
  )
}

export function Dashboard() {
  const overview = useOverview()
  const runs = useRuns({ limit: 6 })
  const exceptions = useExceptions({ status: 'open', limit: 5 })

  if (overview.isLoading) {
    return (
      <div className="space-y-4">
        <div className="grid grid-cols-4 gap-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-28" />
          ))}
        </div>
        <Skeleton className="h-64" />
      </div>
    )
  }
  const o = overview.data
  const totalTxns = Object.values(o?.transactions_by_source ?? {}).reduce(
    (a, b) => a + b, 0,
  )
  const internalTotal = o?.transactions_by_source?.internal ?? 0
  const settledCount =
    (o?.internal_settlement_states?.settled ?? 0) +
    (o?.internal_settlement_states?.over_settled ?? 0)
  const settledRate =
    internalTotal > 0 ? Math.round((settledCount / internalTotal) * 100) : 0
  const runsTotal = Object.values(o?.runs ?? {}).reduce((a, b) => a + b, 0)

  return (
    <div>
      <PageHeader title="Overview" description="Operations at a glance" />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Kpi label="Records reconciled" value={totalTxns} />
        <Kpi
          label="Settled rate"
          value={settledRate}
          suffix="%"
          sub={`${settledCount} of ${internalTotal} internal`}
        />
        <Kpi label="Open exceptions" value={o?.open_exceptions ?? 0} />
        <Kpi label="Runs" value={runsTotal} />
      </div>

      <div className="mt-6 grid grid-cols-1 gap-4 lg:grid-cols-3">
        {/* needs attention */}
        <Card className="p-5 lg:col-span-1">
          <h3 className="mb-3 text-sm font-semibold">Needs attention</h3>
          {exceptions.isLoading && <Skeleton className="h-24" />}
          {exceptions.data?.items.length === 0 && (
            <p className="py-6 text-center text-[13px] text-text-3">
              Queue is clear — nothing open.
            </p>
          )}
          <div className="space-y-2">
            {exceptions.data?.items.map((e) => (
              <Link
                key={e.id}
                to="/app/exceptions/$id"
                params={{ id: e.id }}
                className="group flex items-center justify-between rounded-md border border-border bg-surface-2 px-3 py-2 transition-all duration-150 hover:border-border-strong hover:bg-surface-3"
              >
                <div>
                  <p className="font-mono text-xs text-text-1">{e.reference}</p>
                  <p className="text-xs text-text-3">
                    {e.exception_type.replaceAll('_', ' ')}
                  </p>
                </div>
                <StatusPill status={e.severity} />
              </Link>
            ))}
          </div>
        </Card>

        {/* recent runs */}
        <Card className="p-5 lg:col-span-2">
          <h3 className="mb-3 text-sm font-semibold">Recent runs</h3>
          {runs.isLoading && <Skeleton className="h-24" />}
          {runs.data?.items.length === 0 && (
            <EmptyState
              title="No runs yet"
              body="Import your internal + provider files and kick off a reconciliation run."
            />
          )}
          <div className="space-y-2">
            {runs.data?.items.map((r) => (
              <Link key={r.id} to="/app/runs/$id" params={{ id: r.id }}>
                <InteractiveCard className="flex items-center justify-between p-3">
                  <div className="flex items-center gap-4">
                    <span className="font-mono text-xs text-text-1">
                      {r.reference}
                    </span>
                    <span className="text-xs text-text-3">
                      {r.total_internal_records + r.total_provider_records} records
                    </span>
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="text-xs text-text-2">
                      {r.matched_records} matched
                    </span>
                    <StatusPill status={r.status} />
                  </div>
                </InteractiveCard>
              </Link>
            ))}
          </div>
        </Card>
      </div>
    </div>
  )
}
