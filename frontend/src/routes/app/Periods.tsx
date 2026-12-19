import { useState } from 'react'
import { useExceptions, usePeriod, usePeriods, useRuns } from '../../lib/hooks'
import { api, RequestError } from '../../lib/api'
import { Card, InteractiveCard } from '../../components/ui/Card'
import { EmptyState, Modal, PageHeader, Skeleton } from '../../components/ui/Feedback'
import { Button } from '../../components/ui/Button'
import { Input, Label } from '../../components/ui/Input'
import { StatusPill, RefChip } from '../../components/domain/Bits'
import { DataTable, Td, Tr } from '../../components/ui/DataTable'
import { formatDate, formatDateTime } from '../../lib/format'
import { useNavigate, useParams, Link } from '@tanstack/react-router'
import { useQueryClient } from '@tanstack/react-query'
import { Lock, Plus } from 'lucide-react'

export function PeriodsList() {
  const periods = usePeriods()
  const [open, setOpen] = useState(false)
  const [name, setName] = useState('')
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const qc = useQueryClient()
  const navigate = useNavigate()

  const create = async () => {
    const res = await api<{ id: string }>('/periods', {
      method: 'POST',
      body: {
        period_name: name,
        starts_at: new Date(start).toISOString(),
        ends_at: new Date(end).toISOString(),
      },
    })
    setOpen(false)
    qc.invalidateQueries({ queryKey: ['periods'] })
    navigate({ to: '/app/periods/$id', params: { id: res.id } })
  }

  return (
    <div>
      <PageHeader
        title="Reconciliation periods"
        description="Governed close — summary snapshots are frozen when a period seals"
        actions={
          <Button size="sm" onClick={() => setOpen(true)}>
            <Plus size={14} /> New period
          </Button>
        }
      />
      {periods.isLoading && <Skeleton className="h-48" />}
      {periods.data?.length === 0 && (
        <EmptyState
          title="No periods"
          body="Group runs into accounting windows and close them once exceptions are cleared."
        />
      )}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        {periods.data?.map((p) => (
          <Link key={p.id} to="/app/periods/$id" params={{ id: p.id }}>
            <InteractiveCard className="p-5">
              <div className="flex items-center justify-between">
                <h3 className="font-semibold">{p.period_name}</h3>
                <StatusPill status={p.status} />
              </div>
              <p className="mt-1 font-mono text-xs text-text-3">
                {formatDate(p.starts_at)} → {formatDate(p.ends_at)}
              </p>
              <p className="mt-2 font-mono text-xs text-text-3">{p.reference}</p>
            </InteractiveCard>
          </Link>
        ))}
      </div>

      <Modal open={open} onClose={() => setOpen(false)} title="New period">
        <div className="space-y-4">
          <div>
            <Label>Period name</Label>
            <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="December 2026" />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label>Starts</Label>
              <Input type="datetime-local" value={start} onChange={(e) => setStart(e.target.value)} />
            </div>
            <div>
              <Label>Ends</Label>
              <Input type="datetime-local" value={end} onChange={(e) => setEnd(e.target.value)} />
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
            <Button onClick={create} disabled={!name || !start || !end}>Create</Button>
          </div>
        </div>
      </Modal>
    </div>
  )
}

export function PeriodDetail() {
  const { id } = useParams({ from: '/app/periods/$id' })
  const period = usePeriod(id)
  const runs = useRuns()
  const exceptions = useExceptions({})
  const qc = useQueryClient()
  const [reason, setReason] = useState('')
  const [closeOpen, setCloseOpen] = useState(false)
  const [error, setError] = useState('')

  if (period.isLoading) return <Skeleton className="h-96" />
  if (!period.data) return <EmptyState title="Period not found" />
  const p = period.data

  const periodRuns = (runs.data?.items ?? []).filter(
    (r) =>
      new Date(r.created_at) >= new Date(p.starts_at) &&
      new Date(r.created_at) <= new Date(p.ends_at),
  )
  const outstanding = (exceptions.data?.items ?? []).filter(
    (e) => e.status !== 'resolved' && e.status !== 'accepted',
  )

  const close = async () => {
    setError('')
    try {
      await api(`/periods/${p.id}/close`, {
        method: 'POST',
        body: reason ? { accept_outstanding_reason: reason } : {},
      })
      setCloseOpen(false)
      qc.invalidateQueries({ queryKey: ['period', id] })
      qc.invalidateQueries({ queryKey: ['periods'] })
    } catch (err) {
      setError(err instanceof RequestError ? err.message : 'Close failed')
    }
  }

  const summary = p.close_summary as Record<string, unknown> | null | undefined

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader
        title={p.period_name}
        description={`${formatDate(p.starts_at)} → ${formatDate(p.ends_at)} · ${p.reference}`}
        actions={
          <>
            <StatusPill status={p.status} />
            {p.status !== 'closed' && (
              <Button size="sm" onClick={() => setCloseOpen(true)}>
                <Lock size={14} /> Close period
              </Button>
            )}
          </>
        }
      />

      {/* close checklist */}
      <Card className="mb-5 p-5">
        <h3 className="mb-3 text-sm font-semibold">Close readiness</h3>
        {[
          ['All runs terminal', periodRuns.every((r) => !['pending', 'running'].includes(r.status))],
          ['Exceptions resolved or accepted', outstanding.length === 0],
        ].map(([label, ok]) => (
          <div key={label as string} className="flex items-center gap-2 py-1 text-sm">
            <span className={ok ? 'text-matched' : 'text-warn'}>
              {ok ? '✓' : '●'}
            </span>
            <span className={ok ? 'text-text-1' : 'text-text-2'}>
              {label}
              {!ok && label === 'Exceptions resolved or accepted' && ` (${outstanding.length} outstanding)`}
            </span>
          </div>
        ))}
      </Card>

      {/* frozen summary */}
      {summary && (
        <Card className="mb-5 border-matched/40 bg-matched/5 p-5">
          <h3 className="mb-3 text-sm font-semibold text-matched">
            Frozen close summary
          </h3>
          <pre className="overflow-x-auto font-mono text-xs text-text-2">
            {JSON.stringify(summary, null, 2)}
          </pre>
        </Card>
      )}

      <h3 className="mb-3 text-sm font-semibold">Runs in this period</h3>
      <DataTable headers={['Reference', 'Records', 'Matched', 'Exceptions', 'Status', 'Created']}>
        {periodRuns.map((r) => (
          <Tr key={r.id}>
            <Td><RefChip value={r.reference} /></Td>
            <Td className="font-mono text-xs">{r.total_internal_records + r.total_provider_records}</Td>
            <Td className="font-mono text-xs text-matched">{r.matched_records}</Td>
            <Td className="font-mono text-xs text-warn">{r.exception_records}</Td>
            <Td><StatusPill status={r.status} /></Td>
            <Td className="text-xs text-text-3">{formatDateTime(r.created_at)}</Td>
          </Tr>
        ))}
        {periodRuns.length === 0 && (
          <Tr><Td className="text-center text-text-3">No runs fall in this window.</Td><Td /><Td /><Td /><Td /><Td /></Tr>
        )}
      </DataTable>

      <Modal open={closeOpen} onClose={() => setCloseOpen(false)} title="Close period">
        <div className="space-y-4">
          {outstanding.length > 0 && (
            <div>
              <p className="mb-2 text-sm text-warn">
                {outstanding.length} exception(s) are still outstanding. Provide a
                reason to accept them, or leave blank to close only if clean.
              </p>
              <Label>Accept-outstanding reason</Label>
              <Input
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="e.g. Timing differences reviewed with provider"
              />
            </div>
          )}
          {error && <p className="text-sm text-danger">{error}</p>}
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setCloseOpen(false)}>Cancel</Button>
            <Button onClick={close}>Seal period</Button>
          </div>
        </div>
      </Modal>
    </div>
  )
}
