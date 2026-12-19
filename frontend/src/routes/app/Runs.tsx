import { useMemo, useState } from 'react'
import {
  useImportRecords,
  useImports,
  useRun,
  useRunExceptions,
  useRunMatches,
  useRuns,
  useRunSummary,
} from '../../lib/hooks'
import { api } from '../../lib/api'
import { DataTable, Td, Tr } from '../../components/ui/DataTable'
import { OutcomeBadge, StatusPill, RefChip, MoneyValue, ExceptionTypeBadge } from '../../components/domain/Bits'
import { EmptyState, PageHeader, Skeleton, Drawer, Modal } from '../../components/ui/Feedback'
import { Button } from '../../components/ui/Button'
import { Select } from '../../components/ui/Input'
import { Card } from '../../components/ui/Card'
import { EvidenceTable } from '../../components/domain/EvidenceTable'
import { MatchExplorer } from '../../components/domain/MatchExplorer'
import { formatDateTime } from '../../lib/format'
import type { ReconciliationMatch, Transaction } from '../../lib/types'
import { useNavigate, useParams } from '@tanstack/react-router'
import { useQueryClient } from '@tanstack/react-query'
import { Play, RotateCcw } from 'lucide-react'

export function RunsList() {
  const runs = useRuns()
  const navigate = useNavigate()
  const [internalId, setInternalId] = useState('')
  const [providerImportId, setProviderImportId] = useState('')
  const [busy, setBusy] = useState(false)
  const imports = useImports()

  const internalImports = imports.data?.items.filter((i) => i.import_type === 'internal' && i.status.startsWith('completed')) ?? []
  const providerImports = imports.data?.items.filter((i) => i.import_type === 'provider' && i.status.startsWith('completed')) ?? []

  const startRun = async () => {
    setBusy(true)
    try {
      const res = await api<{ run: { id: string } }>('/reconciliation-runs', {
        method: 'POST',
        body: { internal_import_id: internalId, provider_import_id: providerImportId },
      })
      navigate({ to: '/app/runs/$id', params: { id: res.run.id } })
    } finally {
      setBusy(false)
    }
  }

  return (
    <div>
      <PageHeader
        title="Reconciliation runs"
        description="Deterministic matching — every outcome carries evidence"
      />
      <Card className="mb-5 flex flex-wrap items-end gap-3 p-4">
        <div className="w-56">
          <p className="mb-1 text-xs text-text-3">Internal import</p>
          <Select value={internalId} onChange={(e) => setInternalId(e.target.value)}>
            <option value="">Select…</option>
            {internalImports.map((i) => (
              <option key={i.id} value={i.id}>
                {i.reference} · {i.original_filename}
              </option>
            ))}
          </Select>
        </div>
        <div className="w-56">
          <p className="mb-1 text-xs text-text-3">Provider import</p>
          <Select value={providerImportId} onChange={(e) => setProviderImportId(e.target.value)}>
            <option value="">Select…</option>
            {providerImports.map((i) => (
              <option key={i.id} value={i.id}>
                {i.reference} · {i.original_filename}
              </option>
            ))}
          </Select>
        </div>
        <Button size="md" onClick={startRun} disabled={!internalId || !providerImportId || busy}>
          <Play size={14} /> {busy ? 'Starting…' : 'Run reconciliation'}
        </Button>
      </Card>

      {runs.isLoading && <Skeleton className="h-64" />}
      {runs.data && runs.data.items.length === 0 && (
        <EmptyState
          title="No runs yet"
          body="Pick a completed internal + provider import above and run the engine."
        />
      )}
      {runs.data && runs.data.items.length > 0 && (
        <DataTable
          headers={['Reference', 'Records', 'Matched', 'Exceptions', 'Status', 'Created']}
        >
          {runs.data.items.map((r) => (
            <Tr
              key={r.id}
              onClick={() =>
                navigate({ to: '/app/runs/$id', params: { id: r.id } })
              }
            >
              <Td><RefChip value={r.reference} /></Td>
              <Td className="font-mono text-xs tabular-nums text-text-2">
                {r.total_internal_records} + {r.total_provider_records}
              </Td>
              <Td>
                <span className="font-mono text-xs text-matched">{r.matched_records}</span>
              </Td>
              <Td>
                <span className="font-mono text-xs text-warn">{r.exception_records}</span>
              </Td>
              <Td><StatusPill status={r.status} /></Td>
              <Td className="text-xs text-text-3">{formatDateTime(r.created_at)}</Td>
            </Tr>
          ))}
        </DataTable>
      )}
    </div>
  )
}

function MatchTable({
  matches,
  txnById,
  onSelect,
}: {
  matches: ReconciliationMatch[]
  txnById: Map<string, Transaction>
  onSelect: (m: ReconciliationMatch) => void
}) {
  return (
    <DataTable headers={['Type', 'References', 'Amount', 'Outcome', 'Rule']}>
      {matches.map((m) => {
        const internal = m.items.find((i) => i.record_role === 'internal')
        const txn = internal ? txnById.get(internal.transaction_id) : undefined
        return (
          <Tr key={m.id} onClick={() => onSelect(m)}>
            <Td className="font-mono text-xs">{m.match_type.replaceAll('_', ' ')}</Td>
            <Td className="max-w-56 truncate font-mono text-xs text-text-2">
              {m.items
                .map((i) => txnById.get(i.transaction_id)?.external_reference ?? '?')
                .join(' ↔ ')}
            </Td>
            <Td>
              <MoneyValue minor={txn?.amount_minor} currency={txn?.currency} />
            </Td>
            <Td><OutcomeBadge outcome={m.outcome} /></Td>
            <Td className="font-mono text-xs text-text-3">{m.matching_rule}</Td>
          </Tr>
        )
      })}
    </DataTable>
  )
}

export function RunDetail() {
  const { id } = useParams({ from: '/app/runs/$id' })
  const qc = useQueryClient()
  const run = useRun(id)
  const summary = useRunSummary(id)
  const matches = useRunMatches(id, { page_size: 200 })
  const exceptions = useRunExceptions(id)
  const internalRecords = useImportRecords(run.data?.internal_import_id)
  const providerRecords = useImportRecords(run.data?.provider_import_id)
  const [selected, setSelected] = useState<ReconciliationMatch | null>(null)
  const [confirmRerun, setConfirmRerun] = useState(false)
  const [tab, setTab] = useState<'explorer' | 'matches' | 'exceptions'>('explorer')

  const txnById = useMemo(() => {
    const m = new Map<string, Transaction>()
    internalRecords.data?.forEach((t) => m.set(t.id, t))
    providerRecords.data?.forEach((t) => m.set(t.id, t))
    return m
  }, [internalRecords.data, providerRecords.data])

  if (run.isLoading) return <Skeleton className="h-96" />
  if (!run.data) return <EmptyState title="Run not found" />
  const r = run.data
  const matchList = matches.data?.items ?? []
  const excList = exceptions.data?.items ?? []

  const rerun = async () => {
    const res = await api<{ id: string }>(
      `/reconciliation-runs/${r.id}/rerun`,
      { method: 'POST' },
    )
    setConfirmRerun(false)
    qc.invalidateQueries({ queryKey: ['runs'] })
    window.location.href = `/app/runs/${res.id}`
  }

  return (
    <div>
      <PageHeader
        title={r.reference}
        description={`Engine ${r.engine_version} · rules ${r.matching_rules_version} · ${formatDateTime(r.created_at)}`}
        actions={
          <>
            <StatusPill status={r.status} />
            <Button size="sm" variant="outline" onClick={() => setConfirmRerun(true)}>
              <RotateCcw size={14} /> Rerun
            </Button>
          </>
        }
      />

      {r.last_error && (
        <Card className="mb-4 border-danger/40 bg-danger/10 p-4 text-sm text-danger">
          {r.last_error}
        </Card>
      )}

      <div className="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-5">
        {summary.data &&
          [
            ['Internal', summary.data.total_internal_records, 'text-internal'],
            ['Provider', summary.data.total_provider_records, 'text-provider'],
            ['Matched', summary.data.matched_records, 'text-matched'],
            ['Unmatched internal', summary.data.unmatched_internal, 'text-warn'],
            ['Unmatched provider', summary.data.unmatched_provider, 'text-warn'],
          ].map(([label, v, cls]) => (
            <Card key={label as string} className="p-4">
              <p className="text-xs uppercase tracking-wider text-text-3">
                {label}
              </p>
              <p className={`mt-1 font-mono text-xl tabular-nums ${cls}`}>{v}</p>
            </Card>
          ))}
      </div>

      <div className="mb-4 flex gap-1 border-b border-border">
        {(['explorer', 'matches', 'exceptions'] as const).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={
              'border-b-2 px-4 py-2 text-[13px] font-medium capitalize transition-colors ' +
              (tab === t
                ? 'border-matched text-text-1'
                : 'border-transparent text-text-3 hover:text-text-1')
            }
          >
            {t}
            {t === 'exceptions' && excList.length > 0 && (
              <span className="ml-2 rounded-full bg-warn/15 px-1.5 text-xs text-warn">
                {excList.length}
              </span>
            )}
          </button>
        ))}
      </div>

      {tab === 'explorer' && (
        <MatchExplorer
          matches={matchList}
          internal={internalRecords.data ?? []}
          provider={providerRecords.data ?? []}
          onSelect={setSelected}
        />
      )}
      {tab === 'matches' && (
        <MatchTable matches={matchList} txnById={txnById} onSelect={setSelected} />
      )}
      {tab === 'exceptions' && (
        <DataTable headers={['Reference', 'Type', 'Severity', 'Status', 'Amount (expected → observed)']}>
          {excList.map((e) => (
            <Tr key={e.id} onClick={() => (window.location.href = `/app/exceptions/${e.id}`)}>
              <Td><RefChip value={e.reference} /></Td>
              <Td><ExceptionTypeBadge type={e.exception_type} /></Td>
              <Td><StatusPill status={e.severity} /></Td>
              <Td><StatusPill status={e.status} /></Td>
              <Td className="font-mono text-xs tabular-nums">
                <span className="text-internal">{e.expected_amount_minor ?? '—'}</span>
                <span className="text-text-3"> → </span>
                <span className="text-provider">{e.observed_amount_minor ?? '—'}</span>
              </Td>
            </Tr>
          ))}
        </DataTable>
      )}

      <Drawer
        open={!!selected}
        onClose={() => setSelected(null)}
        title={
          selected && (
            <div className="flex items-center gap-2">
              <OutcomeBadge outcome={selected.outcome} />
              <span className="font-mono text-xs text-text-3">
                {selected.matching_rule}
              </span>
            </div>
          )
        }
      >
        {selected && (
          <div className="space-y-5">
            <div>
              <h4 className="mb-2 text-xs uppercase tracking-wider text-text-3">
                Records
              </h4>
              {selected.items.map((i) => {
                const t = txnById.get(i.transaction_id)
                return (
                  <div
                    key={i.transaction_id}
                    className={
                      'mb-1.5 flex items-center justify-between rounded-md border px-3 py-2 ' +
                      (i.record_role === 'internal'
                        ? 'border-internal/30 bg-internal/5'
                        : 'border-provider/30 bg-provider/5')
                    }
                  >
                    <span className="font-mono text-xs">
                      {t?.external_reference ?? i.transaction_id}
                    </span>
                    <MoneyValue minor={t?.amount_minor} currency={t?.currency} />
                  </div>
                )
              })}
            </div>
            <div>
              <h4 className="mb-2 text-xs uppercase tracking-wider text-text-3">
                Evidence
              </h4>
              <EvidenceTable evidence={selected.evidence} />
            </div>
          </div>
        )}
      </Drawer>

      <Modal
        open={confirmRerun}
        onClose={() => setConfirmRerun(false)}
        title="Rerun this reconciliation?"
      >
        <p className="mb-5 text-sm text-text-2">
          A new run will be created over the same imports with the current rule
          versions. This run stays untouched — results are reproducible.
        </p>
        <div className="flex justify-end gap-2">
          <Button variant="ghost" onClick={() => setConfirmRerun(false)}>
            Cancel
          </Button>
          <Button onClick={rerun}>Rerun</Button>
        </div>
      </Modal>
    </div>
  )
}
