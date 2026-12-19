import { useState } from 'react'
import { useAuth } from '../lib/auth'
import { useNavigate } from '@tanstack/react-router'
import { Button } from '../components/ui/Button'
import { RequestError } from '../lib/api'

export function Login() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [shake, setShake] = useState(false)

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      await login(email, password)
      navigate({ to: '/app' })
    } catch (err) {
      setError(
        err instanceof RequestError ? err.message : 'Sign-in failed — try again',
      )
      setShake(true)
      setTimeout(() => setShake(false), 400)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex min-h-screen bg-bg-0">
      {/* brand panel */}
      <div className="grain convergence-wash relative hidden flex-1 flex-col justify-between p-12 lg:flex">
        <div className="flex items-center gap-2.5">
          <span className="brand-gradient inline-block size-7 rounded-md" />
          <span className="text-lg font-semibold tracking-tight">SettleFlow</span>
        </div>
        <div>
          <h1 className="max-w-md text-4xl font-semibold leading-tight tracking-tight">
            Every transaction{' '}
            <span className="text-gradient">accounted for.</span>
          </h1>
          <p className="mt-4 max-w-sm text-text-2">
            Deterministic reconciliation. Explainable matches. Auditable
            outcomes — for teams that can't afford a mystery.
          </p>
          <div className="mt-8 flex items-center gap-3 font-mono text-xs text-text-3">
            <span className="text-internal">internal</span>
            <span>⟷</span>
            <span className="text-provider">provider</span>
            <span>→</span>
            <span className="text-matched">settled</span>
          </div>
        </div>
        <p className="font-mono text-xs text-text-3">
          engine v1.1 · deterministic · append-only audit
        </p>
      </div>

      {/* form */}
      <div className="flex w-full items-center justify-center p-8 lg:w-[480px] lg:flex-none">
        <form
          onSubmit={submit}
          className={
            'w-full max-w-sm space-y-5 ' + (shake ? 'animate-[shake_.3s]' : '')
          }
          style={{ animation: shake ? 'shake .3s' : undefined }}
        >
          <style>{`@keyframes shake { 0%,100%{transform:translateX(0)} 25%{transform:translateX(-6px)} 75%{transform:translateX(6px)} }`}</style>
          <div className="lg:hidden">
            <span className="brand-gradient inline-block size-8 rounded-md" />
          </div>
          <div>
            <h2 className="text-xl font-semibold">Sign in</h2>
            <p className="mt-1 text-[13px] text-text-2">
              Your operations console
            </p>
          </div>
          <div>
            <label className="mb-1.5 block text-[13px] font-medium text-text-2">
              Email
            </label>
            <input
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="h-10 w-full rounded-md border border-border bg-surface-2 px-3 text-sm outline-none transition-colors focus:border-border-strong"
              placeholder="ops@acme.dev"
            />
          </div>
          <div>
            <label className="mb-1.5 block text-[13px] font-medium text-text-2">
              Password
            </label>
            <input
              type="password"
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="h-10 w-full rounded-md border border-border bg-surface-2 px-3 text-sm outline-none transition-colors focus:border-border-strong"
              placeholder="••••••••••••"
            />
          </div>
          {error && <p className="text-[13px] text-danger">{error}</p>}
          <Button type="submit" disabled={busy} className="w-full">
            {busy ? 'Signing in…' : 'Sign in'}
          </Button>
          <p className="text-center text-xs text-text-3">
            Refresh sessions rotate automatically — your tab stays signed in.
          </p>
        </form>
      </div>
    </div>
  )
}
