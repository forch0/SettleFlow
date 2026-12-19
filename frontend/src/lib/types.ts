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
  file_hash: string
  file_size_bytes: number
  total_records: number
  accepted_records: number
  rejected_records: number
  duplicate_records: number
  row_limit_hit: boolean
  last_error?: string | null
  provider_id?: string | null
  created_at: string
  completed_at?: string | null
}

export interface ImportRowError {
  id: string
  row_number: number
  error_code: string
  error_message: string
  original_data?: Record<string, unknown> | null
}

export interface Transaction {
  id: string
  source: string
  external_reference: string
  normalized_reference: string
  amount_minor: number
  currency: string
  fee_amount_minor?: number | null
  net_amount_minor?: number | null
  transaction_status: string
  transaction_date: string
  settlement_date?: string | null
  settlement_state: string
  provider_reference?: string | null
  settlement_batch_reference?: string | null
  is_duplicate: boolean
  row_number: number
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
  event_type: string
  from_status?: string | null
  to_status?: string | null
  actor_user_id?: string | null
  detail?: string | null
  created_at: string
}

export interface ExceptionNote {
  id: string
  exception_id: string
  author_user_id?: string | null
  body: string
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
  transactions_by_source: Record<string, number>
  internal_settlement_states: Record<string, number>
  open_exceptions: number
  open_exceptions_by_severity: Record<string, number>
  runs: Record<string, number>
  imports_total: number
  open_periods: number
  [key: string]: unknown
}

export interface AuditLog {
  id: string
  organization_id?: string | null
  user_id?: string | null
  action: string
  resource_type?: string | null
  resource_id?: string | null
  details?: Record<string, unknown> | null
  created_at: string
}
