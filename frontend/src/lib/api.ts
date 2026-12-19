import type { ApiError } from './types'

const BASE = '/api/v1'

let accessToken: string | null = null
let refreshPromise: Promise<boolean> | null = null
const authListeners = new Set<(authed: boolean) => void>()

export function setAccessToken(token: string | null) {
  accessToken = token
}

export function onAuthChange(fn: (authed: boolean) => void) {
  authListeners.add(fn)
  return () => {
    authListeners.delete(fn)
  }
}

function emitAuth(authed: boolean) {
  authListeners.forEach((fn) => fn(authed))
}

export class RequestError extends Error {
  code: string
  status: number
  details?: unknown

  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message)
    this.status = status
    this.code = code
    this.details = details
  }
}

async function tryRefresh(): Promise<boolean> {
  refreshPromise ??= (async () => {
    try {
      const res = await fetch(`${BASE}/auth/refresh`, {
        method: 'POST',
        credentials: 'include',
      })
      if (!res.ok) return false
      const body = await res.json()
      accessToken = body.access_token
      return true
    } catch {
      return false
    } finally {
      setTimeout(() => (refreshPromise = null), 0)
    }
  })()
  return refreshPromise
}

export async function bootstrapSession(): Promise<boolean> {
  const ok = await tryRefresh()
  emitAuth(ok)
  return ok
}

interface Options {
  method?: string
  body?: unknown
  formData?: FormData
  headers?: Record<string, string>
  retry?: boolean
}

export async function api<T>(path: string, opts: Options = {}): Promise<T> {
  const { method = 'GET', body, formData, headers = {}, retry = true } = opts
  const res = await fetch(`${BASE}${path}`, {
    method,
    credentials: 'include',
    headers: {
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
      ...headers,
    },
    body: formData ?? (body !== undefined ? JSON.stringify(body) : undefined),
  })

  if (res.status === 401 && retry) {
    if (await tryRefresh()) return api<T>(path, { ...opts, retry: false })
    emitAuth(false)
  }

  if (!res.ok) {
    let parsed: ApiError | null = null
    try {
      parsed = await res.json()
    } catch {
      /* non-JSON error body */
    }
    throw new RequestError(
      res.status,
      parsed?.error?.code ?? 'REQUEST_FAILED',
      parsed?.error?.message ?? `Request failed (${res.status})`,
      parsed?.error?.details,
    )
  }
  if (res.status === 204) return undefined as T
  return res.json()
}

export async function login(email: string, password: string) {
  const body = await api<{ access_token: string }>('/auth/login', {
    method: 'POST',
    body: { email, password },
    retry: false,
  })
  accessToken = body.access_token
  emitAuth(true)
  return body
}

export async function logout() {
  try {
    await api('/auth/logout', { method: 'POST', retry: false })
  } finally {
    accessToken = null
    emitAuth(false)
  }
}

export function qs(params: Record<string, unknown>): string {
  const p = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== '') p.set(k, String(v))
  }
  const s = p.toString()
  return s ? `?${s}` : ''
}
