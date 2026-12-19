import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from 'react'
import { api, bootstrapSession, login as apiLogin, logout as apiLogout, onAuthChange } from './api'
import type { User } from './types'

interface AuthState {
  user: User | null
  ready: boolean
  login: (email: string, password: string) => Promise<void>
  logout: () => Promise<void>
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [ready, setReady] = useState(false)

  useEffect(() => {
    let cancelled = false
    bootstrapSession().then(async (ok) => {
      if (cancelled) return
      if (ok) {
        try {
          setUser(await api<User>('/auth/me'))
        } catch {
          setUser(null)
        }
      }
      setReady(true)
    })
    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    return onAuthChange((authed) => {
      if (!authed) setUser(null)
    })
  }, [])

  const login = useCallback(async (email: string, password: string) => {
    await apiLogin(email, password)
    setUser(await api<User>('/auth/me'))
  }, [])

  const logout = useCallback(async () => {
    await apiLogout()
    setUser(null)
  }, [])

  return (
    <AuthContext.Provider value={{ user, ready, login, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth outside AuthProvider')
  return ctx
}
