const SYMBOLS: Record<string, string> = {
  NGN: '₦',
  USD: '$',
  EUR: '€',
  GBP: '£',
  KES: 'KSh ',
  GHS: 'GH₵',
  ZAR: 'R',
}

export function formatMoney(minor: number, currency = 'NGN'): string {
  const symbol = SYMBOLS[currency] ?? `${currency} `
  const major = minor / 100
  return `${symbol}${major.toLocaleString('en-US', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`
}

export function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString('en-GB', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  })
}

export function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString('en-GB', {
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function timeAgo(iso: string): string {
  const diff = Date.now() - new Date(iso).getTime()
  const mins = Math.floor(diff / 60_000)
  if (mins < 1) return 'just now'
  if (mins < 60) return `${mins}m ago`
  const hours = Math.floor(mins / 60)
  if (hours < 24) return `${hours}h ago`
  const days = Math.floor(hours / 24)
  if (days < 30) return `${days}d ago`
  return formatDate(iso)
}

export const OUTCOME_LABELS: Record<string, string> = {
  exact_match: 'Exact match',
  fee_adjusted_match: 'Fee-adjusted',
  group_match: 'Group match',
  mismatch: 'Mismatch',
  potential_match: 'Potential match',
  partial_match: 'Partial match',
}

export const EXCEPTION_LABELS: Record<string, string> = {
  amount_mismatch: 'Amount mismatch',
  currency_mismatch: 'Currency mismatch',
  fee_discrepancy: 'Fee discrepancy',
  missing_settlement: 'Missing settlement',
  awaiting_settlement: 'Awaiting settlement',
  unknown_provider_transaction: 'Unknown provider txn',
  duplicate_internal_record: 'Duplicate (internal)',
  duplicate_provider_record: 'Duplicate (provider)',
  potential_match: 'Potential match',
  partial_settlement: 'Partial settlement',
  delayed_settlement: 'Delayed settlement',
}
