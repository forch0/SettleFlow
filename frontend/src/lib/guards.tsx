import { useAuth } from './auth'
import { Navigate } from '@tanstack/react-router'
import type { ReactNode } from 'react'

export function RequireAuth({ children }: { children: ReactNode }) {
  const { user, ready } = useAuth()
  if (!ready) {
    return (
      <div className="flex h-screen items-center justify-center bg-bg-0">
        <div className="skeleton h-8 w-40 rounded-md" />
      </div>
    )
  }
  if (!user) return <Navigate to="/login" />
  return <>{children}</>
}

export function RedirectIfAuthed({ children }: { children: ReactNode }) {
  const { user, ready } = useAuth()
  if (!ready) return null
  if (user) return <Navigate to="/app" />
  return <>{children}</>
}
