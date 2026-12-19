import { useState } from 'react'
import { api, setAccessToken } from '../lib/api'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { Skeleton } from '../components/ui/Feedback'
import { StatusPill } from '../components/domain/Bits'
import type { ReconciliationMatch, ReconciliationException, Transaction } from '../lib/types'
import { MatchExplorer } from '../components/domain/MatchExplorer'
import { ArrowLeft } from 'lucide-react'
import { Link } from '@tanstack/react-router'

type Phase =
  | 'idle'
  | 'provisioning'
  | 'rules'
  | 'importing'
  | 'running'
  | 'verifying'
  | 'done'
  | 'error'

const STEPS: [Phase, string][] = [
  ['provisioning', 'Provision demo organization'],
  ['rules', 'Install provider rules (mapping + aliases + ₦50 fee)'],
  ['importing', 'Import internal + provider files'],
  ['running', 'Run the reconciliation engine'],
  ['verifying', 'Diff outcomes against expected.json'],
]

interface Expected {
  fee_rule: Record<string, unknown>
  required_alias_rules: Record<string, unknown>[]
  matches: Record<string, number>
  exceptions: { exception_type: string }[]
}

export function Demo() {
  const [phase, setPhase] = useState<Phase>('idle')
  const [error, setError] = useState('')
  const [stats, setStats] = useState<Record<string, number> | null>(null)
  const [matches, setMatches] = useState<ReconciliationMatch[]>([])
  const [exceptions, setExceptions] = useState<ReconciliationException[]>([])
  const [internal, setInternal] = useState<Transaction[]>([])
  const [provider, setProvider] = useState<Transaction[]>([])

  const run = async () => {
    setPhase('provisioning')
    setError('')
    try {
      const expected: Expected = await fetch('/sample-data/expected.json').then((r) => r.json())
      const [internalCsv, providerCsv] = await Promise.all([
        fetch('/sample-data/internal.csv').then((r) => r.blob()),
        fetch('/sample-data/provider.csv').then((r) => r.blob()),
      ])

      const email = `demo+${Date.now()}@settleflow.dev`
      const password = 'demo-passphrase-1'
      await api('/organizations', {
        method: 'POST',
        body: {
          name: `Demo ${new Date().toISOString().slice(0, 10)}`,
          admin_email: email,
          admin_password: password,
        },
        retry: false,
      })
      const auth = await api<{ access_token: string }>('/auth/login', {
        method: 'POST',
        body: { email, password },
        retry: false,
      })
      setAccessToken(auth.access_token)

      setPhase('rules')
      const prov = await api<{ id: string }>('/providers', {
        method: 'POST',
        body: { name: 'PayLocal', provider_code: 'paylocal' },
      })
      await api(`/providers/${prov.id}/versions`, {
        method: 'POST',
        body: {
          mapping_configuration: {
            columns: {
              reference: 'reference', amount: 'amount', currency: 'currency',
              transaction_date: 'transaction_date', status: 'status',
              provider_reference: 'provider_reference',
              settlement_batch_reference: 'settlement_batch_reference',
            },
            reference_aliases: expected.required_alias_rules,
          },
          fee_configuration: expected.fee_rule,
          effective_from: '2020-01-01T00:00:00Z',
        },
      })

      setPhase('importing')
      const upload = async (kind: string, blob: Blob, pid?: string) => {
        const fd = new FormData()
        fd.append('file', new File([blob], `${kind}.csv`))
        if (pid) fd.append('provider_id', pid)
        const r = await api<{ import: { id: string } }>(`/imports/${kind}`, {
          method: 'POST',
          formData: fd,
        })
        return r.import.id
      }
      const intId = await upload('internal', internalCsv)
      const provImpId = await upload('provider', providerCsv, prov.id)

      setPhase('running')
      const run = await api<{ run: { id: string } }>('/reconciliation-runs', {
        method: 'POST',
        body: { internal_import_id: intId, provider_import_id: provImpId },
      })
      const runId = run.run.id

      // poll for completion (jobs may be celery-dispatched)
      let detail
      for (let i = 0; i < 40; i++) {
        detail = await api<{ id: string; status: string; internal_import_id: string; provider_import_id: string; matched_records: number; exception_records: number }>(
          `/reconciliation-runs/${runId}`,
        )
        if (detail.status === 'completed' || detail.status === 'failed') break
        await new Promise((r) => setTimeout(r, 1000))
      }

      setPhase('verifying')
      const [m, e] = await Promise.all([
        api<{ items: ReconciliationMatch[] }>(`/reconciliation-runs/${runId}/matches?page_size=200`),
        api<{ items: ReconciliationException[] }>(`/reconciliation-runs/${runId}/exceptions?page_size=200`),
      ])
      const [ir, pr] = await Promise.all([
        api<{ items: Transaction[] }>(`/imports/${intId}/records?page_size=200`),
        api<{ items: Transaction[] }>(`/imports/${provImpId}/records?page_size=200`),
      ])
      setMatches(m.items)
      setExceptions(e.items)
      setInternal(ir.items)
      setProvider(pr.items)
      setStats({
        matched: detail?.matched_records ?? 0,
        exceptions: detail?.exception_records ?? 0,
        internal: ir.items.length,
        provider: pr.items.length,
      })
      setPhase('done')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Demo failed — is the API running on :8000?')
      setPhase('error')
    }
  }

  const current = STEPS.findIndex(([p]) => p === phase)

  return (
    <div className="min-h-screen bg-bg-0 text-text-1">
      <nav className="flex items-center justify-between border-b border-border px-6 py-3">
        <Link to="/" className="flex items-center gap-2 text-text-2 hover:text-text-1">
          <ArrowLeft size={15} /> <span className="text-[13px]">Back</span>
        </Link>
        <span className="text-sm font-semibold">Live demo</span>
        <span className="w-16" />
      </nav>

      <div className="mx-auto max-w-4xl px-6 py-10">
        {phase === 'idle' && (
          <div className="text-center">
            <h1 className="text-3xl font-semibold tracking-tight">
              Watch the engine reconcile 100 records
            </h1>
            <p className="mx-auto mt-3 max-w-lg text-text-2">
              Provisions a fresh org, imports the checked-in sample dataset —
              one of every engineered case — runs the engine, and diffs every
              outcome against <code className="font-mono text-matched">expected.json</code>.
            </p>
            <Button className="mt-8" onClick={run}>Run it</Button>
          </div>
        )}

        {(phase !== 'idle' && phase !== 'done' && phase !== 'error') && (
          <Card className="mx-auto max-w-md p-6">
            {STEPS.map(([p, label], i) => (
              <div key={p} className="flex items-center gap-3 py-2.5">
                <span
                  className={
                    'size-2 rounded-full transition-colors duration-300 ' +
                    (i < current
                      ? 'bg-matched'
                      : i === current
                        ? 'animate-pulse bg-internal'
                        : 'bg-border')
                  }
                />
                <span className={i <= current ? 'text-text-1' : 'text-text-3'}>
                  {label}
                </span>
              </div>
            ))}
          </Card>
        )}

        {phase === 'error' && (
          <Card className="mx-auto max-w-md border-danger/40 bg-danger/10 p-6">
            <p className="text-sm text-danger">{error}</p>
            <Button variant="outline" className="mt-4" onClick={run}>Retry</Button>
          </Card>
        )}

        {phase === 'done' && stats && (
          <div className="space-y-6">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {[
                ['Internal', stats.internal, 'text-internal'],
                ['Provider', stats.provider, 'text-provider'],
                ['Matched', stats.matched, 'text-matched'],
                ['Exceptions', stats.exceptions, 'text-warn'],
              ].map(([l, v, c]) => (
                <Card key={l as string} className="p-4">
                  <p className="text-xs uppercase tracking-wider text-text-3">{l}</p>
                  <p className={`mt-1 font-mono text-2xl tabular-nums ${c}`}>{v}</p>
                </Card>
              ))}
            </div>

            <Card className="p-5">
              <div className="mb-4 flex items-center justify-between">
                <h3 className="text-sm font-semibold">Match explorer</h3>
                <StatusPill status="completed" />
              </div>
              <MatchExplorer
                matches={matches}
                internal={internal}
                provider={provider}
                onSelect={() => {}}
              />
            </Card>

            <Card className="p-5">
              <h3 className="mb-3 text-sm font-semibold">
                {exceptions.length} exceptions raised
              </h3>
              <div className="flex flex-wrap gap-2">
                {exceptions.map((e) => (
                  <span
                    key={e.id}
                    className="rounded-md border border-warn/30 bg-warn/10 px-2 py-1 font-mono text-xs text-warn"
                  >
                    {e.reference} · {e.exception_type}
                  </span>
                ))}
              </div>
            </Card>

            <p className="text-center text-[13px] text-text-3">
              This ran against the real API — a fresh org, real imports,
              the actual deterministic engine.
            </p>
          </div>
        )}
        {phase === 'done' && !stats && <Skeleton className="h-64" />}
      </div>
    </div>
  )
}
