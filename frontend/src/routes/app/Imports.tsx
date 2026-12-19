import { useState } from 'react'
import { useImports, useImport, useImportErrors, useProviders } from '../../lib/hooks'
import { api } from '../../lib/api'
import { DataTable, Td, Tr } from '../../components/ui/DataTable'
import { StatusPill, RefChip } from '../../components/domain/Bits'
import { EmptyState, PageHeader, Skeleton } from '../../components/ui/Feedback'
import { Button } from '../../components/ui/Button'
import { Select, Label } from '../../components/ui/Input'
import { Badge } from '../../components/ui/Badge'
import { Card } from '../../components/ui/Card'
import { formatDateTime } from '../../lib/format'
import { Link, useNavigate, useParams } from '@tanstack/react-router'
import { useQueryClient } from '@tanstack/react-query'
import { Upload, FileUp } from 'lucide-react'
import { useRef } from 'react'

export function ImportsList() {
  const [type, setType] = useState('')
  const imports = useImports(type ? { import_type: type } : {})
  const navigate = useNavigate()

  return (
    <div>
      <PageHeader
        title="Imports"
        description="Files flowing into the ledger"
        actions={
          <Link to="/app/imports/new">
            <Button size="sm">
              <Upload size={14} /> Upload file
            </Button>
          </Link>
        }
      />
      <div className="mb-4 flex gap-2">
        <Select
          value={type}
          onChange={(e) => setType(e.target.value)}
          className="w-44"
        >
          <option value="">All types</option>
          <option value="internal">Internal</option>
          <option value="provider">Provider</option>
        </Select>
      </div>
      {imports.isLoading && <Skeleton className="h-64" />}
      {imports.data && imports.data.items.length === 0 && (
        <EmptyState
          title="No imports yet"
          body="Drop in a CSV or XLSX — parsing, validation and dedupe are handled for you."
        />
      )}
      {imports.data && imports.data.items.length > 0 && (
        <DataTable
          headers={['Reference', 'Type', 'File', 'Rows ok / dup / err', 'Status', 'Uploaded']}
        >
          {imports.data.items.map((i) => (
            <Tr
              key={i.id}
              onClick={() =>
                navigate({ to: '/app/imports/$id', params: { id: i.id } })
              }
            >
              <Td><RefChip value={i.reference} /></Td>
              <Td>
                <Badge tone={i.import_type === 'internal' ? 'internal' : 'provider'}>
                  {i.import_type}
                </Badge>
              </Td>
              <Td className="text-text-2">{i.original_filename}</Td>
              <Td className="font-mono text-xs tabular-nums">
                <span className="text-matched">{i.accepted_rows}</span>
                <span className="text-text-3"> / </span>
                <span className="text-provider">{i.duplicate_rows}</span>
                <span className="text-text-3"> / </span>
                <span className="text-danger">{i.error_rows}</span>
              </Td>
              <Td><StatusPill status={i.status} /></Td>
              <Td className="text-xs text-text-3">{formatDateTime(i.created_at)}</Td>
            </Tr>
          ))}
        </DataTable>
      )}
    </div>
  )
}

export function ImportNew() {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const providers = useProviders()
  const [importType, setImportType] = useState<'internal' | 'provider'>('internal')
  const [providerId, setProviderId] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [dragging, setDragging] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)

  const submit = async () => {
    if (!file) return
    setBusy(true)
    setError('')
    try {
      const fd = new FormData()
      fd.append('file', file)
      if (importType === 'provider' && providerId)
        fd.append('provider_id', providerId)
      const res = await api<{ import: { id: string } }>(`/imports/${importType}`, {
        method: 'POST',
        formData: fd,
      })
      qc.invalidateQueries({ queryKey: ['imports'] })
      navigate({ to: '/app/imports/$id', params: { id: res.import.id } })
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Upload failed')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto max-w-xl">
      <PageHeader title="Upload a file" description="CSV or XLSX — normalized on ingest" />
      <div className="space-y-5">
        <div className="grid grid-cols-2 gap-2">
          {(['internal', 'provider'] as const).map((t) => (
            <button
              key={t}
              onClick={() => setImportType(t)}
              className={
                'rounded-[10px] border p-4 text-left transition-all duration-150 ' +
                (importType === t
                  ? t === 'internal'
                    ? 'border-internal/50 bg-internal/10'
                    : 'border-provider/50 bg-provider/10'
                  : 'border-border bg-surface-1 hover:border-border-strong')
              }
            >
              <p className={`text-sm font-semibold ${t === 'internal' ? 'text-internal' : 'text-provider'}`}>
                {t === 'internal' ? 'Internal records' : 'Provider records'}
              </p>
              <p className="mt-0.5 text-xs text-text-3">
                {t === 'internal'
                  ? 'Your ledger of initiated transactions'
                  : 'The settlement file from the provider'}
              </p>
            </button>
          ))}
        </div>

        {importType === 'provider' && (
          <div>
            <Label>Provider</Label>
            <Select value={providerId} onChange={(e) => setProviderId(e.target.value)}>
              <option value="">Select provider…</option>
              {providers.data?.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.provider_code})
                </option>
              ))}
            </Select>
          </div>
        )}

        <div
          onDragOver={(e) => {
            e.preventDefault()
            setDragging(true)
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault()
            setDragging(false)
            setFile(e.dataTransfer.files[0] ?? null)
          }}
          onClick={() => inputRef.current?.click()}
          className={
            'relative flex cursor-pointer flex-col items-center justify-center rounded-[10px] border border-dashed px-6 py-12 text-center transition-all duration-200 ' +
            (dragging
              ? 'border-matched bg-matched/5 scale-[1.01]'
              : 'border-border-strong bg-surface-1 hover:border-matched/50')
          }
        >
          <input
            ref={inputRef}
            type="file"
            accept=".csv,.xlsx"
            className="hidden"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
          <FileUp size={28} className={dragging ? 'text-matched' : 'text-text-3'} />
          {file ? (
            <p className="mt-3 font-mono text-sm text-text-1">{file.name}</p>
          ) : (
            <p className="mt-3 text-sm text-text-2">
              Drop your file here, or click to browse
            </p>
          )}
        </div>

        {error && <p className="text-sm text-danger">{error}</p>}
        <Button
          onClick={submit}
          disabled={!file || busy || (importType === 'provider' && !providerId)}
          className="w-full"
        >
          {busy ? 'Uploading…' : 'Upload and process'}
        </Button>
      </div>
    </div>
  )
}

export function ImportDetail() {
  const { id } = useParams({ from: '/app/imports/$id' })
  const imp = useImport(id)
  const errors = useImportErrors(id)

  if (imp.isLoading) return <Skeleton className="h-64" />
  if (!imp.data) return <EmptyState title="Import not found" />
  const d = imp.data

  return (
    <div>
      <PageHeader
        title={d.reference}
        description={d.original_filename}
        actions={<StatusPill status={d.status} />}
      />
      <div className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
        {[
          ['Total rows', d.total_rows],
          ['Accepted', d.accepted_rows],
          ['Duplicates', d.duplicate_rows],
          ['Row errors', d.error_rows],
        ].map(([label, v]) => (
          <Card key={label} className="p-4">
            <p className="text-xs uppercase tracking-wider text-text-3">{label}</p>
            <p className="mt-1 font-mono text-xl tabular-nums">{v}</p>
          </Card>
        ))}
      </div>
      <h3 className="mb-3 text-sm font-semibold">Row errors</h3>
      {errors.isLoading && <Skeleton className="h-32" />}
      {errors.data && errors.data.length === 0 && (
        <p className="text-[13px] text-text-3">Every row parsed cleanly.</p>
      )}
      {errors.data && errors.data.length > 0 && (
        <DataTable headers={['Row', 'Field', 'Code', 'Message', 'Raw value']}>
          {errors.data.map((e) => (
            <Tr key={e.id}>
              <Td className="font-mono text-xs">{e.row_number}</Td>
              <Td className="font-mono text-xs text-text-2">{e.field ?? '—'}</Td>
              <Td><Badge tone="danger">{e.error_code ?? 'error'}</Badge></Td>
              <Td className="text-xs">{e.message}</Td>
              <Td className="max-w-48 truncate font-mono text-xs text-text-3">
                {e.raw_value ?? '—'}
              </Td>
            </Tr>
          ))}
        </DataTable>
      )}
    </div>
  )
}
