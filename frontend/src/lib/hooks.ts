/** TanStack Query hooks for the v1 API surface. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, qs } from './api'
import type {
  ExceptionEvent,
  ExceptionNote,
  Import,
  ImportRowError,
  OverviewReport,
  Page,
  Provider,
  ReconciliationException,
  ReconciliationMatch,
  ReconciliationPeriod,
  ReconciliationRun,
  RuleVersion,
  RunSummary,
  Transaction,
  User,
} from './types'

export function useProviders() {
  return useQuery({
    queryKey: ['providers'],
    queryFn: () => api<Page<Provider>>('/providers'),
    select: (p) => p.items,
  })
}

export function useRuleVersions(providerId?: string) {
  return useQuery({
    queryKey: ['rule-versions', providerId],
    queryFn: () =>
      api<Page<RuleVersion> | RuleVersion[]>(
        `/providers/${providerId}/versions`,
      ),
    enabled: !!providerId,
    select: (p) => (Array.isArray(p) ? p : p.items),
  })
}

export function useImports(params: Record<string, unknown> = {}) {
  return useQuery({
    queryKey: ['imports', params],
    queryFn: () => api<Page<Import>>(`/imports${qs(params)}`),
    refetchInterval: (q) => {
      const items = q.state.data?.items ?? []
      return items.some((i) => i.status === 'pending' || i.status === 'processing')
        ? 2000
        : false
    },
  })
}

export function useImport(id?: string) {
  return useQuery({
    queryKey: ['import', id],
    queryFn: () => api<Import>(`/imports/${id}`),
    enabled: !!id,
    refetchInterval: (q) =>
      q.state.data?.status === 'pending' || q.state.data?.status === 'processing'
        ? 1500
        : false,
  })
}

export function useImportRecords(id?: string) {
  return useQuery({
    queryKey: ['import-records', id],
    queryFn: () =>
      api<Page<Transaction>>(`/imports/${id}/records?page_size=200`),
    enabled: !!id,
    select: (p) => p.items,
  })
}

export function useImportErrors(id?: string) {
  return useQuery({
    queryKey: ['import-errors', id],
    queryFn: () =>
      api<Page<ImportRowError> | ImportRowError[]>(`/imports/${id}/errors`),
    enabled: !!id,
    select: (p) => (Array.isArray(p) ? p : p.items),
  })
}

export function useRuns(params: Record<string, unknown> = {}) {
  return useQuery({
    queryKey: ['runs', params],
    queryFn: () => api<Page<ReconciliationRun>>(`/reconciliation-runs${qs(params)}`),
    refetchInterval: (q) => {
      const items = q.state.data?.items ?? []
      return items.some(
        (r) => r.status === 'pending' || r.status === 'running',
      )
        ? 2000
        : false
    },
  })
}

export function useRun(id?: string) {
  return useQuery({
    queryKey: ['run', id],
    queryFn: () => api<ReconciliationRun>(`/reconciliation-runs/${id}`),
    enabled: !!id,
    refetchInterval: (q) =>
      q.state.data?.status === 'pending' || q.state.data?.status === 'running'
        ? 1500
        : false,
  })
}

export function useRunSummary(id?: string) {
  return useQuery({
    queryKey: ['run-summary', id],
    queryFn: () => api<RunSummary>(`/reconciliation-runs/${id}/summary`),
    enabled: !!id,
  })
}

export function useRunMatches(id?: string, params: Record<string, unknown> = {}) {
  return useQuery({
    queryKey: ['run-matches', id, params],
    queryFn: () =>
      api<Page<ReconciliationMatch>>(
        `/reconciliation-runs/${id}/matches${qs(params)}`,
      ),
    enabled: !!id,
  })
}

export function useRunExceptions(id?: string) {
  return useQuery({
    queryKey: ['run-exceptions', id],
    queryFn: () =>
      api<Page<ReconciliationException>>(
        `/reconciliation-runs/${id}/exceptions`,
      ),
    enabled: !!id,
  })
}

export function useExceptions(params: Record<string, unknown> = {}) {
  return useQuery({
    queryKey: ['exceptions', params],
    queryFn: () =>
      api<Page<ReconciliationException>>(`/exceptions${qs(params)}`),
  })
}

export function useException(id?: string) {
  return useQuery({
    queryKey: ['exception', id],
    queryFn: () => api<ReconciliationException>(`/exceptions/${id}`),
    enabled: !!id,
  })
}

export function useExceptionEvents(id?: string) {
  return useQuery({
    queryKey: ['exception-events', id],
    queryFn: () =>
      api<ExceptionEvent[] | Page<ExceptionEvent>>(`/exceptions/${id}/events`),
    enabled: !!id,
    select: (p) => (Array.isArray(p) ? p : p.items),
  })
}

export function useExceptionNotes(id?: string) {
  return useQuery({
    queryKey: ['exception-notes', id],
    queryFn: () =>
      api<ExceptionNote[] | Page<ExceptionNote>>(`/exceptions/${id}/notes`),
    enabled: !!id,
    select: (p) => (Array.isArray(p) ? p : p.items),
  })
}

export function useExceptionMutation(id?: string) {
  const qc = useQueryClient()
  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ['exception', id] })
    qc.invalidateQueries({ queryKey: ['exception-events', id] })
    qc.invalidateQueries({ queryKey: ['exception-notes', id] })
    qc.invalidateQueries({ queryKey: ['exceptions'] })
  }
  const transition = useMutation({
    mutationFn: (to_status: string) =>
      api(`/exceptions/${id}/transition`, { method: 'POST', body: { to_status } }),
    onSuccess: invalidate,
  })
  const addNote = useMutation({
    mutationFn: (body: string) =>
      api(`/exceptions/${id}/notes`, { method: 'POST', body: { body } }),
    onSuccess: invalidate,
  })
  const resolve = useMutation({
    mutationFn: (payload: { outcome: string; category: string; explanation: string }) =>
      api(`/exceptions/${id}/resolve`, { method: 'POST', body: payload }),
    onSuccess: invalidate,
  })
  const assign = useMutation({
    mutationFn: (user_id: string | null) =>
      api(`/exceptions/${id}/assign`, { method: 'POST', body: { user_id } }),
    onSuccess: invalidate,
  })
  return { transition, addNote, resolve, assign }
}

export function usePeriods() {
  return useQuery({
    queryKey: ['periods'],
    queryFn: () => api<Page<ReconciliationPeriod>>('/periods'),
    select: (p) => p.items,
  })
}

export function usePeriod(id?: string) {
  return useQuery({
    queryKey: ['period', id],
    queryFn: () => api<ReconciliationPeriod>(`/periods/${id}`),
    enabled: !!id,
  })
}

export function useOverview() {
  return useQuery({
    queryKey: ['report-overview'],
    queryFn: () => api<OverviewReport>('/reports/overview'),
    refetchInterval: 30_000,
  })
}

export function useTeam() {
  return useQuery({
    queryKey: ['team'],
    queryFn: () => api<Page<User>>('/users'),
    select: (p) => p.items,
  })
}

export function useAuditLog() {
  return useQuery({
    queryKey: ['audit'],
    queryFn: () =>
      api<Page<{ id: string; action: string; actor_id?: string; entity_type?: string; entity_id?: string; created_at: string; detail?: Record<string, unknown> }>>('/audit-logs'),
    select: (p) => p.items,
  })
}
