import { useState } from 'react'
import {
  useException,
  useExceptionEvents,
  useExceptionMutation,
  useExceptionNotes,
  useExceptions,
  useTeam,
} from '../../lib/hooks'
import { DataTable, Td, Tr } from '../../components/ui/DataTable'
import {
  ExceptionTypeBadge,
  MoneyValue,
  RefChip,
  SeverityDot,
  StatusPill,
} from '../../components/domain/Bits'
import { EmptyState, Modal, PageHeader, Skeleton } from '../../components/ui/Feedback'
import { Button } from '../../components/ui/Button'
import { Input, Label, Select } from '../../components/ui/Input'
import { Card } from '../../components/ui/Card'
import { EvidenceTable } from '../../components/domain/EvidenceTable'
import { formatDateTime, timeAgo } from '../../lib/format'
import { useNavigate, useParams } from '@tanstack/react-router'
import { useQueryClient } from '@tanstack/react-query'

// /transition accepts only investigating/escalated — resolved/accepted
// go through /resolve with an outcome + explanation.
const STATUS_ACTIONS: Record<string, string[]> = {
  open: ['investigating', 'escalated'],
  investigating: ['escalated'],
  escalated: ['investigating'],
}

export function ExceptionsQueue() {
  const [status, setStatus] = useState('')
  const exceptions = useExceptions(status ? { status } : {})
  const navigate = useNavigate()

  return (
    <div>
      <PageHeader
        title="Exception queue"
        description="Every divergence lands here — triage, resolve, or accept"
      />
      <div className="mb-4 flex gap-2">
        <Select value={status} onChange={(e) => setStatus(e.target.value)} className="w-48">
          <option value="">All statuses</option>
          {['open', 'investigating', 'escalated', 'resolved', 'accepted'].map((s) => (
            <option key={s} value={s}>{s.replaceAll('_', ' ')}</option>
          ))}
        </Select>
      </div>
      {exceptions.isLoading && <Skeleton className="h-64" />}
      {exceptions.data && exceptions.data.items.length === 0 && (
        <EmptyState
          title="Queue is clear"
          body="No exceptions match this filter — everything reconciled."
        />
      )}
      {exceptions.data && exceptions.data.items.length > 0 && (
        <DataTable
          headers={['Reference', 'Type', 'Severity', 'Status', 'Age', 'Assignee']}
        >
          {exceptions.data.items.map((e) => (
            <Tr
              key={e.id}
              onClick={() =>
                navigate({ to: '/app/exceptions/$id', params: { id: e.id } })
              }
            >
              <Td><RefChip value={e.reference} /></Td>
              <Td><ExceptionTypeBadge type={e.exception_type} /></Td>
              <Td><SeverityDot severity={e.severity} /></Td>
              <Td><StatusPill status={e.status} /></Td>
              <Td className="text-xs text-text-3">{timeAgo(e.created_at)}</Td>
              <Td className="text-xs text-text-2">
                {e.assigned_to_email ?? (e.assigned_to ? 'assigned' : '—')}
              </Td>
            </Tr>
          ))}
        </DataTable>
      )}
    </div>
  )
}

export function ExceptionWorkspace() {
  const { id } = useParams({ from: '/app/exceptions/$id' })
  const qc = useQueryClient()
  const exc = useException(id)
  const events = useExceptionEvents(id)
  const notes = useExceptionNotes(id)
  const team = useTeam()
  const { transition, addNote, resolve, assign } = useExceptionMutation(id)
  const [note, setNote] = useState('')
  const [resolveOpen, setResolveOpen] = useState(false)
  const [outcome, setOutcome] = useState<'resolved' | 'accepted'>('resolved')
  const [category, setCategory] = useState('other')
  const [explanation, setExplanation] = useState('')

  if (exc.isLoading) return <Skeleton className="h-96" />
  if (!exc.data) return <EmptyState title="Exception not found" />
  const e = exc.data
  const allowed = STATUS_ACTIONS[e.status] ?? []

  const timeline = [
    ...(events.data ?? []).map((ev) => ({
      key: `e${ev.id}`,
      kind: 'event' as const,
      label:
        ev.event_type === 'status_change'
          ? `${ev.from_status ?? '?'} → ${ev.to_status}`
          : ev.event_type.replaceAll('_', ' '),
      detail: ev.detail ?? undefined,
      at: ev.created_at,
    })),
    ...(notes.data ?? []).map((n) => ({
      key: `n${n.id}`,
      kind: 'note' as const,
      label: n.body,
      detail: undefined as string | undefined,
      at: n.created_at,
    })),
  ].sort(
    (a, b) =>
      new Date(a.at).getTime() - new Date(b.at).getTime() ||
      (a.kind === 'event' ? -1 : 1),
  )

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader
        title={e.reference}
        description={`Opened ${formatDateTime(e.created_at)}`}
        actions={
          <>
            <ExceptionTypeBadge type={e.exception_type} />
            <StatusPill status={e.status} />
            <SeverityDot severity={e.severity} />
          </>
        }
      />

      {/* amounts */}
      <Card className="mb-5 flex items-center justify-between p-5">
        <div>
          <p className="text-xs uppercase tracking-wider text-internal">Expected (internal)</p>
          <MoneyValue
            minor={e.expected_amount_minor}
            currency={e.currency ?? undefined}
            className="text-xl text-internal"
          />
        </div>
        <span className="text-2xl text-text-3">⟷</span>
        <div className="text-right">
          <p className="text-xs uppercase tracking-wider text-provider">Observed (provider)</p>
          <MoneyValue
            minor={e.observed_amount_minor}
            currency={e.currency ?? undefined}
            className="text-xl text-provider"
          />
        </div>
      </Card>

      {/* actions */}
      <Card className="mb-5 p-4">
        <div className="flex flex-wrap items-center gap-2">
          {allowed.map((s) => (
            <Button
              key={s}
              size="sm"
              variant={s === 'escalated' ? 'danger' : 'outline'}
              disabled={transition.isPending}
              onClick={() => transition.mutate(s)}
            >
              → {s.replaceAll('_', ' ')}
            </Button>
          ))}
          {e.status !== 'resolved' && e.status !== 'accepted' && (
            <>
              <Button
                size="sm"
                onClick={() => {
                  setOutcome('resolved')
                  setResolveOpen(true)
                }}
              >
                Resolve…
              </Button>
              <Button
                size="sm"
                variant="outline"
                onClick={() => {
                  setOutcome('accepted')
                  setResolveOpen(true)
                }}
              >
                Accept…
              </Button>
            </>
          )}
          <div className="ml-auto flex items-center gap-2">
            <Select
              value={e.assigned_to ?? ''}
              onChange={(ev) => assign.mutate(ev.target.value || null)}
              className="w-44"
            >
              <option value="">Unassigned</option>
              {team.data?.map((u) => (
                <option key={u.id} value={u.id}>{u.email}</option>
              ))}
            </Select>
          </div>
        </div>
      </Card>

      {/* evidence */}
      {e.evidence && (
        <Card className="mb-5 p-5">
          <h3 className="mb-3 text-sm font-semibold">Why it was raised</h3>
          <EvidenceTable evidence={e.evidence} />
        </Card>
      )}

      {/* timeline */}
      <Card className="mb-5 p-5">
        <h3 className="mb-4 text-sm font-semibold">History</h3>
        <div className="space-y-0">
          {timeline.map((t, i) => (
            <div key={t.key} className="relative flex gap-3 pb-4 last:pb-0">
              {i < timeline.length - 1 && (
                <span className="absolute left-[5px] top-4 h-full w-px bg-border" />
              )}
              <span
                className={
                  'mt-1.5 size-[11px] shrink-0 rounded-full ' +
                  (t.kind === 'note' ? 'bg-internal' : 'bg-border-strong')
                }
              />
              <div className="min-w-0 flex-1">
                <p className="text-[13px] text-text-1">
                  {t.kind === 'note' ? 'Note' : ''}{' '}
                  <span className={t.kind === 'event' ? 'font-mono' : ''}>{t.label}</span>
                </p>
                {t.detail && (
                  <p className="text-xs text-text-3">{t.detail}</p>
                )}
                <p className="text-xs text-text-3">{timeAgo(t.at)}</p>
              </div>
            </div>
          ))}
          {timeline.length === 0 && (
            <p className="text-[13px] text-text-3">No history yet.</p>
          )}
        </div>
      </Card>

      {/* note editor */}
      <Card className="p-5">
        <h3 className="mb-3 text-sm font-semibold">Add a note</h3>
        <textarea
          value={note}
          onChange={(ev) => setNote(ev.target.value)}
          rows={3}
          placeholder="What did you find?"
          className="w-full resize-y rounded-md border border-border bg-surface-2 px-3 py-2 text-sm text-text-1 placeholder:text-text-3 outline-none focus:border-border-strong"
        />
        <div className="mt-2 flex justify-end">
          <Button
            size="sm"
            disabled={!note.trim() || addNote.isPending}
            onClick={() => {
              addNote.mutate(note.trim())
              setNote('')
            }}
          >
            Post note
          </Button>
        </div>
      </Card>

      {/* resolve modal */}
      <Modal
        open={resolveOpen}
        onClose={() => setResolveOpen(false)}
        title={outcome === 'resolved' ? 'Resolve exception' : 'Accept exception'}
      >
        <div className="space-y-4">
          <div>
            <Label>Category</Label>
            <Select value={category} onChange={(ev) => setCategory(ev.target.value)}>
              {['timing', 'fees', 'data_quality', 'operational', 'other'].map((c) => (
                <option key={c} value={c}>{c.replaceAll('_', ' ')}</option>
              ))}
            </Select>
          </div>
          <div>
            <Label>Explanation</Label>
            <Input
              value={explanation}
              onChange={(ev) => setExplanation(ev.target.value)}
              placeholder="Why is this resolved? (required for audit)"
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setResolveOpen(false)}>Cancel</Button>
            <Button
              disabled={!explanation.trim() || resolve.isPending}
              onClick={() => {
                resolve.mutate(
                  { outcome, category, explanation: explanation.trim() },
                  { onSuccess: () => setResolveOpen(false) },
                )
                qc.invalidateQueries({ queryKey: ['exceptions'] })
              }}
            >
              {outcome === 'resolved' ? 'Resolve' : 'Accept'}
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  )
}
