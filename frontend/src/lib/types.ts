/** API shapes mirroring backend response schemas (v1). */

export interface User {
  id: string
  organization_id: string
  email: string
  role: string
  is_active: boolean
  created_at: string
}

export interface AuthTokens {
  access_token: string
  token_type: string
  expires_in?: number
}

export interface ApiError {
  error: { code: string; message: string; details?: unknown }
}

export interface Page<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export interface Provider {
  id: string
  organization_id: string
  name: string
  provider_code: string
  configuration?: Record<string, unknown> | null
  created_at: string
  updated_at: string
}

export interface RuleVersion {
  id: string
  provider_id: string
  version: number
  mapping_configuration: Record<string, unknown>
  fee_configuration?: Record<string, unknown> | null
  effective_from: string
  effective_until?: string | null
  created_by?: string | null
  created_at: string
}

export interface Import {
  id: string
  reference: string
  import_type: 'internal' | 'provider'
  status: string
  original_filename: string
  total_rows: number
  accepted_rows: number
  duplicate_rows: number
  error_rows: number
  provider_id?: string | null
  content_hash: string
  created_at: string
  completed_at?: string | null
}

export interface ImportRowError {
  id: string
  row_number: number
  field?: string | null
  error_code?: string | null
  message: string
  raw_value?: string | null
}

export interface Transaction {
  id: string
  reference: string
  normalized_reference: string
  amount_minor: number
  currency: string
  transaction_date: string
  status: string
  canonical_type: string
  provider_reference?: string | null
  settlement_batch_reference?: string | null
  is_duplicate: boolean
  settlement_state?: string | null
}

export interface EvidenceCheck {
  field: string
  expected: unknown
  observed: unknown
  passed: boolean
}

export interface MatchEvidence {
  rule?: string
  outcome?: string
  stage?: number
  checks?: EvidenceCheck[]
  matched_via?: string
  [key: string]: unknown
}

export interface MatchItem {
  transaction_id: string
  record_role: 'internal' | 'provider'
}

export interface ReconciliationMatch {
  id: string
  match_type: string
  outcome: string
  matching_rule: string
  rule_version: string
  evidence?: MatchEvidence
  items: MatchItem[]
  created_at: string
}

export interface ReconciliationRun {
  id: string
  reference: string
  status: string
  internal_import_id: string
  provider_import_id: string
  provider_id?: string | null
  total_internal_records: number
  total_provider_records: number
  matched_records: number
  exception_records: number
  engine_version?: string
  matching_rules_version?: string
  created_at: string
  completed_at?: string | null
  last_error?: string | null
}

export interface RunSummary {
  run_id: string
  status: string
  total_internal_records: number
  total_provider_records: number
  matched_records: number
  unmatched_internal: number
  unmatched_provider: number
  outcomes: Record<string, number>
}

export interface ReconciliationException {
  id: string
  reference: string
  exception_type: string
  severity: string
  status: string
  reconciliation_run_id: string
  internal_transaction_id?: string | null
  provider_transaction_id?: string | null
  expected_amount_minor?: number | null
  observed_amount_minor?: number | null
  currency?: string | null
  evidence?: MatchEvidence | null
  assigned_to?: string | null
  assigned_to_email?: string | null
  created_at: string
  updated_at: string
}

export interface ExceptionEvent {
  id: string
  seq: number
  event_type: string
  from_status?: string | null
  to_status?: string | null
  actor_id?: string | null
  payload?: Record<string, unknown>
  created_at: string
}

export interface ExceptionNote {
  id: string
  seq: number
  body: string
  author_id?: string | null
  created_at: string
}

export interface ReconciliationPeriod {
  id: string
  reference: string
  period_name: string
  starts_at: string
  ends_at: string
  status: string
  close_summary?: Record<string, unknown> | null
  created_at: string
}

export interface Settlement {
  id: string
  transaction_id: string
  provider_transaction_id: string
  amount_minor: number
  currency: string
  settlement_date?: string | null
  leg_state?: string | null
}

export interface OverviewReport {
  total_transactions: number
  total_matched: number
  match_rate: number
  open_exceptions: number
  exceptions_by_status: Record<string, number>
  exceptions_by_severity: Record<string, number>
  runs_total: number
  runs_by_status: Record<string, number>
  [key: string]: unknown
}
