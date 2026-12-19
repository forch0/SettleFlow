import { cn } from '../../lib/cn'
import { useAuth } from '../../lib/auth'
import {
  Link,
  Outlet,
  useNavigate,
  useRouterState,
} from '@tanstack/react-router'
import {
  ArrowLeftRight,
  FileUp,
  GitCompareArrows,
  LayoutDashboard,
  AlertTriangle,
  CalendarClock,
  BarChart3,
  Users,
  ScrollText,
  Settings,
  LogOut,
  Sun,
  Moon,
  Monitor,
} from 'lucide-react'
import { useEffect, useState } from 'react'

const NAV = [
  { to: '/app', label: 'Dashboard', icon: LayoutDashboard, exact: true },
  { to: '/app/imports', label: 'Imports', icon: FileUp },
  { to: '/app/runs', label: 'Reconciliation', icon: GitCompareArrows },
  { to: '/app/exceptions', label: 'Exceptions', icon: AlertTriangle },
  { to: '/app/providers', label: 'Providers', icon: ArrowLeftRight },
  { to: '/app/periods', label: 'Periods', icon: CalendarClock },
  { to: '/app/reports', label: 'Reports', icon: BarChart3 },
  { to: '/app/team', label: 'Team', icon: Users },
  { to: '/app/audit', label: 'Audit log', icon: ScrollText },
  { to: '/app/settings', label: 'Settings', icon: Settings },
] as const

export type Theme = 'dark' | 'light' | 'system'

export function useTheme(): [Theme, (t: Theme) => void] {
  const [theme, setTheme] = useState<Theme>(
    () => (localStorage.getItem('sf-theme') as Theme) || 'dark',
  )
  useEffect(() => {
    const effective =
      theme === 'system'
        ? matchMedia('(prefers-color-scheme: light)').matches
          ? 'light'
          : 'dark'
        : theme
    document.documentElement.dataset.theme = effective
    localStorage.setItem('sf-theme', theme)
  }, [theme])
  return [theme, setTheme]
}

function ThemeToggle() {
  const [theme, setTheme] = useTheme()
  const order: Theme[] = ['dark', 'light', 'system']
  const next = order[(order.indexOf(theme) + 1) % order.length]
  const Icon = theme === 'dark' ? Moon : theme === 'light' ? Sun : Monitor
  return (
    <button
      onClick={() => setTheme(next)}
      title={`Theme: ${theme} (click for ${next})`}
      className="rounded-md p-2 text-text-3 transition-colors hover:bg-surface-3 hover:text-text-1"
    >
      <Icon size={16} />
    </button>
  )
}

export function AppShell() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const pathname = useRouterState({ select: (s) => s.location.pathname })
  const [collapsed, setCollapsed] = useState(false)

  return (
    <div className="flex h-screen bg-bg-0 text-text-1">
      {/* sidebar */}
      <aside
        className={cn(
          'flex flex-col border-r border-border bg-bg-1 transition-[width] duration-200',
          collapsed ? 'w-14' : 'w-56',
        )}
      >
        <div className="flex h-14 items-center gap-2.5 border-b border-border px-4">
          <span className="brand-gradient inline-block size-6 shrink-0 rounded-md" />
          {!collapsed && (
            <span className="font-semibold tracking-tight">SettleFlow</span>
          )}
        </div>
        <nav className="flex-1 space-y-0.5 overflow-y-auto p-2">
          {NAV.map(({ to, label, icon: Icon, ...rest }) => {
            const active =
              'exact' in rest && rest.exact
                ? pathname === to
                : pathname.startsWith(to)
            return (
              <Link
                key={to}
                to={to}
                title={label}
                className={cn(
                  'flex items-center gap-2.5 rounded-md px-2.5 py-2 text-[13px] ' +
                    'transition-all duration-150',
                  active
                    ? 'bg-surface-3 text-text-1 font-medium'
                    : 'text-text-2 hover:bg-surface-2 hover:text-text-1',
                )}
              >
                <Icon
                  size={16}
                  className={cn('shrink-0', active && 'text-matched')}
                />
                {!collapsed && label}
              </Link>
            )
          })}
        </nav>
        <button
          onClick={() => setCollapsed((c) => !c)}
          className="m-2 rounded-md p-2 text-[11px] text-text-3 hover:bg-surface-2 hover:text-text-1 transition-colors"
        >
          {collapsed ? '»' : '« collapse'}
        </button>
      </aside>

      {/* main column */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 items-center justify-between border-b border-border bg-bg-1 px-5">
          <div className="text-[13px] text-text-3">
            {pathname
              .split('/')
              .filter(Boolean)
              .map((s) => s.replaceAll('-', ' '))
              .join(' / ')}
          </div>
          <div className="flex items-center gap-1">
            <ThemeToggle />
            <div className="ml-2 flex items-center gap-2">
              <span className="flex size-7 items-center justify-center rounded-full bg-surface-3 text-xs font-semibold text-text-1">
                {user?.email?.[0]?.toUpperCase()}
              </span>
              {!collapsed && null}
              <span className="hidden text-[13px] text-text-2 sm:block">
                {user?.email}
              </span>
            </div>
            <button
              onClick={async () => {
                await logout()
                navigate({ to: '/login' })
              }}
              title="Sign out"
              className="ml-1 rounded-md p-2 text-text-3 transition-colors hover:bg-surface-3 hover:text-danger"
            >
              <LogOut size={16} />
            </button>
          </div>
        </header>
        <main className="min-h-0 flex-1 overflow-y-auto p-6">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
