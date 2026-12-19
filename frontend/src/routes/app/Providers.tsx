import { useState } from 'react'
import { useProviders, useRuleVersions } from '../../lib/hooks'
import { api } from '../../lib/api'
import { InteractiveCard } from '../../components/ui/Card'
import { EmptyState, Modal, PageHeader, Skeleton } from '../../components/ui/Feedback'
import { Button } from '../../components/ui/Button'
import { Input, Label, Select } from '../../components/ui/Input'
import { Badge } from '../../components/ui/Badge'
import { StatusPill } from '../../components/domain/Bits'
import { formatDate, formatMoney } from '../../lib/format'
import { useQueryClient } from '@tanstack/react-query'
import { Plus } from 'lucide-react'

export function ProvidersList() {
  const providers = useProviders()
  const [createOpen, setCreateOpen] = useState(false)
  const [name, setName] = useState('')
  const [code, setCode] = useState('')
  const [selected, setSelected] = useState<string | null>(null)
  const qc = useQueryClient()

  const create = async () => {
    await api('/providers', {
      method: 'POST',
      body: { name, provider_code: code },
    })
    setCreateOpen(false)
    setName('')
    setCode('')
    qc.invalidateQueries({ queryKey: ['providers'] })
  }

  return (
    <div>
      <PageHeader
        title="Providers"
        description="Each provider carries versioned mapping + fee + alias rules"
        actions={
          <Button size="sm" onClick={() => setCreateOpen(true)}>
            <Plus size={14} /> New provider
          </Button>
        }
      />
      {providers.isLoading && <Skeleton className="h-48" />}
      {providers.data?.length === 0 && (
        <EmptyState
          title="No providers yet"
          body="Add your settlement provider, then attach a rule version describing how to read their files."
        />
      )}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        {providers.data?.map((p) => (
          <InteractiveCard
            key={p.id}
            className="p-5"
            onClick={() => setSelected(selected === p.id ? null : p.id)}
          >
            <div className="flex items-center justify-between">
              <h3 className="font-semibold">{p.name}</h3>
              <Badge tone="provider">{p.provider_code}</Badge>
            </div>
            <p className="mt-1 text-xs text-text-3">
              Added {formatDate(p.created_at)}
            </p>
            {selected === p.id && <ProviderDetail providerId={p.id} />}
          </InteractiveCard>
        ))}
      </div>

      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title="New provider">
        <div className="space-y-4">
          <div>
            <Label>Name</Label>
            <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="PayLocal" />
          </div>
          <div>
            <Label>Provider code</Label>
            <Input
              value={code}
              onChange={(e) => setCode(e.target.value.toLowerCase())}
              placeholder="paylocal"
              className="font-mono"
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setCreateOpen(false)}>Cancel</Button>
            <Button onClick={create} disabled={!name.trim() || !code.trim()}>Create</Button>
          </div>
        </div>
      </Modal>
    </div>
  )
}

function ProviderDetail({ providerId }: { providerId: string }) {
  const versions = useRuleVersions(providerId)
  const [open, setOpen] = useState(false)
  const qc = useQueryClient()
  const [cols, setCols] = useState({
    reference: 'reference',
    amount: 'amount',
    currency: 'currency',
    transaction_date: 'transaction_date',
    status: 'status',
    provider_reference: 'provider_reference',
    settlement_batch_reference: 'settlement_batch_reference',
  })
  const [aliasJson, setAliasJson] = useState('[]')
  const [feeType, setFeeType] = useState('none')
  const [feeFixed, setFeeFixed] = useState('')
  const [feeBps, setFeeBps] = useState('')
  const [gross, setGross] = useState('25000')
  const [error, setError] = useState('')

  const feePreview = (() => {
    const g = Math.round(parseFloat(gross || '0') * 100)
    if (!g) return null
    const fixed = feeType !== 'none' ? Math.round(parseFloat(feeFixed || '0') * 100) : 0
    const bps = feeType !== 'none' ? parseInt(feeBps || '0', 10) : 0
    const fee = (feeType === 'fixed' || feeType === 'fixed_plus_percentage' ? fixed : 0)
      + (feeType === 'percentage' || feeType === 'fixed_plus_percentage'
        ? Math.round((g * bps) / 10000)
        : 0)
    return { fee, net: g - fee }
  })()

  const save = async () => {
    setError('')
    let aliases: unknown[] = []
    try {
      aliases = JSON.parse(aliasJson || '[]')
    } catch {
      setError('Alias rules must be valid JSON')
      return
    }
    const fee =
      feeType === 'none'
        ? null
        : {
            type: feeType,
            ...(feeType !== 'percentage' && {
              fixed_amount_minor: Math.round(parseFloat(feeFixed || '0') * 100),
            }),
            ...(feeType !== 'fixed' && {
              percentage_bps: parseInt(feeBps || '0', 10),
            }),
          }
    try {
      await api(`/providers/${providerId}/versions`, {
        method: 'POST',
        body: {
          mapping_configuration: {
            columns: cols,
            reference_aliases: aliases,
          },
          fee_configuration: fee,
          effective_from: new Date().toISOString(),
        },
      })
      setOpen(false)
      qc.invalidateQueries({ queryKey: ['rule-versions', providerId] })
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to save')
    }
  }

  return (
    <div className="mt-4 border-t border-border pt-4" onClick={(e) => e.stopPropagation()}>
      <div className="mb-3 flex items-center justify-between">
        <h4 className="text-xs font-semibold uppercase tracking-wider text-text-3">
          Rule versions
        </h4>
        <Button size="sm" variant="outline" onClick={() => setOpen(true)}>
          <Plus size={13} /> New version
        </Button>
      </div>
      {versions.isLoading && <Skeleton className="h-20" />}
      {versions.data?.length === 0 && (
        <p className="text-xs text-text-3">No versions — create one to start importing.</p>
      )}
      <div className="space-y-2">
        {versions.data?.map((v) => (
          <div
            key={v.id}
            className="flex items-center justify-between rounded-md border border-border bg-surface-2 px-3 py-2"
          >
            <div className="flex items-center gap-2">
              <Badge tone="matched">v{v.version}</Badge>
              <span className="text-xs text-text-2">
                effective {formatDate(v.effective_from)}
              </span>
            </div>
            <StatusPill status={v.effective_until ? 'closed' : 'open'} />
          </div>
        ))}
      </div>

      <Modal open={open} onClose={() => setOpen(false)} title="New rule version">
        <div className="max-h-[70vh] space-y-4 overflow-y-auto pr-1">
          <div>
            <Label>Column mapping (canonical → CSV header)</Label>
            <div className="grid grid-cols-2 gap-2">
              {Object.entries(cols).map(([k, v]) => (
                <div key={k}>
                  <p className="mb-1 font-mono text-[11px] text-text-3">{k}</p>
                  <Input
                    value={v}
                    onChange={(e) => setCols({ ...cols, [k]: e.target.value })}
                    className="h-8 font-mono text-xs"
                  />
                </div>
              ))}
            </div>
          </div>
          <div>
            <Label>Reference aliases (JSON)</Label>
            <Input
              value={aliasJson}
              onChange={(e) => setAliasJson(e.target.value)}
              className="font-mono text-xs"
              placeholder='[{"id":"strip_pl","field":"provider_reference","transform":"strip_prefix","argument":"PL-"}]'
            />
          </div>
          <div>
            <Label>Fee rule</Label>
            <Select value={feeType} onChange={(e) => setFeeType(e.target.value)}>
              <option value="none">No fee</option>
              <option value="fixed">Fixed amount</option>
              <option value="percentage">Percentage (bps)</option>
              <option value="fixed_plus_percentage">Fixed + percentage</option>
            </Select>
          </div>
          {feeType !== 'none' && (
            <div className="grid grid-cols-2 gap-2">
              {(feeType === 'fixed' || feeType === 'fixed_plus_percentage') && (
                <div>
                  <Label>Fixed amount</Label>
                  <Input value={feeFixed} onChange={(e) => setFeeFixed(e.target.value)} placeholder="50.00" />
                </div>
              )}
              {(feeType === 'percentage' || feeType === 'fixed_plus_percentage') && (
                <div>
                  <Label>Basis points</Label>
                  <Input value={feeBps} onChange={(e) => setFeeBps(e.target.value)} placeholder="200 = 2%" />
                </div>
              )}
            </div>
          )}
          <div className="rounded-md border border-border bg-surface-2 p-3">
            <Label>Preview — gross amount</Label>
            <Input value={gross} onChange={(e) => setGross(e.target.value)} className="font-mono" />
            {feePreview && (
              <p className="mt-2 font-mono text-xs text-text-2">
                fee {formatMoney(feePreview.fee)} → net{' '}
                <span className="text-matched">{formatMoney(feePreview.net)}</span>
              </p>
            )}
          </div>
          {error && <p className="text-xs text-danger">{error}</p>}
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
            <Button onClick={save}>Save version</Button>
          </div>
        </div>
      </Modal>
    </div>
  )
}
