import { useAuditLog, useOverview, useTeam } from '../../lib/hooks'
import { api } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { Card } from '../../components/ui/Card'
import { EmptyState, PageHeader, Skeleton } from '../../components/ui/Feedback'
import { Badge } from '../../components/ui/Badge'
import { DataTable, Td, Tr } from '../../components/ui/DataTable'
import { formatDateTime } from '../../lib/format'
import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'

export function Reports() {
  const overview = useOverview()

  if (overview.isLoading) return <Skeleton className="h-96" />
  const o = overview.data

  const severities = Object.entries(o?.open_exceptions_by_severity ?? {})
  const states = Object.entries(o?.internal_settlement_states ?? {})
  const runsByStatus = Object.entries(o?.runs ?? {})

  return (
    <div>
      <PageHeader title="Reports" description="Org-level rollups" />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card className="p-5">
          <h3 className="mb-3 text-sm font-semibold">Settlement states (internal)</h3>
          {states.length === 0 && (
            <p className="text-[13px] text-text-3">Nothing to report yet.</p>
          )}
          <div className="space-y-2">
            {states.map(([k, v]) => (
              <div key={k} className="flex items-center gap-3">
                <span className="w-28 text-xs text-text-2">{k.replaceAll('_', ' ')}</span>
                <div className="h-2 flex-1 rounded-full bg-surface-3">
                  <div
                    className="h-2 rounded-full bg-matched transition-all duration-500"
                    style={{ width: `${Math.min(100, (v / Math.max(...states.map(([, n]) => n), 1)) * 100)}%` }}
                  />
                </div>
                <span className="w-10 text-right font-mono text-xs">{v}</span>
              </div>
            ))}
          </div>
        </Card>
        <Card className="p-5">
          <h3 className="mb-3 text-sm font-semibold">Open exceptions by severity</h3>
          {severities.length === 0 && (
            <p className="text-[13px] text-text-3">Queue is clear.</p>
          )}
          <div className="space-y-2">
            {severities.map(([k, v]) => (
              <div key={k} className="flex items-center gap-3">
                <span className="w-28 text-xs text-text-2">{k}</span>
                <div className="h-2 flex-1 rounded-full bg-surface-3">
                  <div
                    className="h-2 rounded-full transition-all duration-500"
                    style={{
                      width: `${Math.min(100, (v / Math.max(...severities.map(([, n]) => n), 1)) * 100)}%`,
                      background: k === 'high' || k === 'critical' ? 'var(--danger)' : 'var(--warn)',
                    }}
                  />
                </div>
                <span className="w-10 text-right font-mono text-xs">{v}</span>
              </div>
            ))}
          </div>
        </Card>
        <Card className="p-5">
          <h3 className="mb-3 text-sm font-semibold">Runs by status</h3>
          <div className="space-y-2">
            {runsByStatus.map(([k, v]) => (
              <div key={k} className="flex items-center justify-between border-b border-border pb-1.5 last:border-0">
                <span className="text-xs text-text-2">{k}</span>
                <span className="font-mono text-xs">{v}</span>
              </div>
            ))}
          </div>
        </Card>
      </div>
      <pre className="mt-6 overflow-x-auto rounded-[10px] border border-border bg-surface-1 p-5 font-mono text-xs text-text-2">
        {JSON.stringify(o, null, 2)}
      </pre>
    </div>
  )
}

export function Team() {
  const team = useTeam()
  const qc = useQueryClient()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [role, setRole] = useState('analyst')

  const invite = async () => {
    await api('/users', { method: 'POST', body: { email, password, role } })
    setEmail('')
    setPassword('')
    qc.invalidateQueries({ queryKey: ['team'] })
  }

  return (
    <div>
      <PageHeader title="Team" description="Org members and roles" />
      <Card className="mb-5 flex flex-wrap items-end gap-3 p-4">
        <div>
          <p className="mb-1 text-xs text-text-3">Email</p>
          <input
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="ops@acme.dev"
            className="h-9 w-56 rounded-md border border-border bg-surface-2 px-3 text-sm outline-none focus:border-border-strong"
          />
        </div>
        <div>
          <p className="mb-1 text-xs text-text-3">Password</p>
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="h-9 w-44 rounded-md border border-border bg-surface-2 px-3 text-sm outline-none focus:border-border-strong"
          />
        </div>
        <div>
          <p className="mb-1 text-xs text-text-3">Role</p>
          <select
            value={role}
            onChange={(e) => setRole(e.target.value)}
            className="h-9 rounded-md border border-border bg-surface-2 px-3 text-sm outline-none"
          >
            <option value="analyst">Analyst</option>
            <option value="finance_manager">Finance manager</option>
            <option value="auditor">Auditor</option>
            <option value="administrator">Administrator</option>
          </select>
        </div>
        <button
          onClick={invite}
          disabled={!email || !password}
          className="h-9 rounded-md bg-matched px-4 text-sm font-semibold text-[#06110c] transition-all hover:brightness-110 disabled:opacity-50"
        >
          Invite
        </button>
      </Card>
      <DataTable headers={['Email', 'Role', 'Status', 'Joined']}>
        {team.data?.map((u) => (
          <Tr key={u.id}>
            <Td className="text-sm">{u.email}</Td>
            <Td><Badge tone="internal">{u.role}</Badge></Td>
            <Td><Badge tone={u.is_active ? 'matched' : 'danger'}>{u.is_active ? 'active' : 'disabled'}</Badge></Td>
            <Td className="text-xs text-text-3">{formatDateTime(u.created_at)}</Td>
          </Tr>
        ))}
      </DataTable>
    </div>
  )
}

export function Audit() {
  const audit = useAuditLog()
  return (
    <div>
      <PageHeader title="Audit log" description="Append-only — every action, attributed" />
      {audit.isLoading && <Skeleton className="h-64" />}
      {audit.data?.length === 0 && (
        <EmptyState title="No audit events" />
      )}
      {audit.data && audit.data.length > 0 && (
        <DataTable headers={['When', 'Action', 'Resource', 'Actor']}>
          {audit.data.map((a) => (
            <Tr key={a.id}>
              <Td className="font-mono text-xs text-text-3">{formatDateTime(a.created_at)}</Td>
              <Td><Badge tone="neutral" className="font-mono">{a.action}</Badge></Td>
              <Td className="font-mono text-xs text-text-2">
                {a.resource_type
                  ? `${a.resource_type}:${(a.resource_id ?? '').slice(0, 8)}`
                  : '—'}
              </Td>
              <Td className="font-mono text-xs text-text-3">
                {a.user_id ? a.user_id.slice(0, 8) : 'system'}
              </Td>
            </Tr>
          ))}
        </DataTable>
      )}
    </div>
  )
}

export function Settings() {
  const { user } = useAuth()
  return (
    <div className="mx-auto max-w-xl">
      <PageHeader title="Settings" />
      <Card className="space-y-4 p-5">
        <div>
          <p className="text-xs uppercase tracking-wider text-text-3">Signed in as</p>
          <p className="mt-1 text-sm">{user?.email}</p>
        </div>
        <div>
          <p className="text-xs uppercase tracking-wider text-text-3">Role</p>
          <Badge tone="internal" className="mt-1">{user?.role}</Badge>
        </div>
        <div>
          <p className="text-xs uppercase tracking-wider text-text-3">Organization</p>
          <p className="mt-1 font-mono text-xs text-text-2">{user?.organization_id}</p>
        </div>
        <div>
          <p className="text-xs uppercase tracking-wider text-text-3">Theme</p>
          <p className="mt-1 text-[13px] text-text-2">
            Toggle in the top bar — dark / light / system, persisted locally.
          </p>
        </div>
      </Card>
    </div>
  )
}
