import {
  createRootRoute,
  createRoute,
  createRouter,
  Outlet,
} from '@tanstack/react-router'
import { AuthProvider } from './lib/auth'
import { RequireAuth, RedirectIfAuthed } from './lib/guards'
import { AppShell } from './components/shell/AppShell'
import { Landing } from './routes/Landing'
import { Login } from './routes/Login'
import { Demo } from './routes/Demo'
import { Dashboard } from './routes/app/Dashboard'
import { ImportsList, ImportNew, ImportDetail } from './routes/app/Imports'
import { RunsList, RunDetail } from './routes/app/Runs'
import { ExceptionsQueue, ExceptionWorkspace } from './routes/app/Exceptions'
import { ProvidersList } from './routes/app/Providers'
import { PeriodsList, PeriodDetail } from './routes/app/Periods'
import { Reports, Team, Audit, Settings } from './routes/app/Misc'

const rootRoute = createRootRoute({
  component: () => (
    <AuthProvider>
      <Outlet />
    </AuthProvider>
  ),
})

const landingRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/',
  component: Landing,
})

const loginRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/login',
  component: () => (
    <RedirectIfAuthed>
      <Login />
    </RedirectIfAuthed>
  ),
})

const demoRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/demo',
  component: Demo,
})

const appRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/app',
  component: () => (
    <RequireAuth>
      <AppShell />
    </RequireAuth>
  ),
})

const dashboardRoute = createRoute({
  getParentRoute: () => appRoute,
  path: '/',
  component: Dashboard,
})

const importsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: '/imports',
  component: ImportsList,
})
const importNewRoute = createRoute({
  getParentRoute: () => appRoute,
  path: '/imports/new',
  component: ImportNew,
})
const importDetailRoute = createRoute({
  getParentRoute: () => appRoute,
  path: '/imports/$id',
  component: ImportDetail,
})

const runsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: '/runs',
  component: RunsList,
})
const runDetailRoute = createRoute({
  getParentRoute: () => appRoute,
  path: '/runs/$id',
  component: RunDetail,
})

const exceptionsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: '/exceptions',
  component: ExceptionsQueue,
})
const exceptionDetailRoute = createRoute({
  getParentRoute: () => appRoute,
  path: '/exceptions/$id',
  component: ExceptionWorkspace,
})

const providersRoute = createRoute({
  getParentRoute: () => appRoute,
  path: '/providers',
  component: ProvidersList,
})

const periodsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: '/periods',
  component: PeriodsList,
})
const periodDetailRoute = createRoute({
  getParentRoute: () => appRoute,
  path: '/periods/$id',
  component: PeriodDetail,
})

const reportsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: '/reports',
  component: Reports,
})
const teamRoute = createRoute({
  getParentRoute: () => appRoute,
  path: '/team',
  component: Team,
})
const auditRoute = createRoute({
  getParentRoute: () => appRoute,
  path: '/audit',
  component: Audit,
})
const settingsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: '/settings',
  component: Settings,
})

const routeTree = rootRoute.addChildren([
  landingRoute,
  loginRoute,
  demoRoute,
  appRoute.addChildren([
    dashboardRoute,
    importsRoute,
    importNewRoute,
    importDetailRoute,
    runsRoute,
    runDetailRoute,
    exceptionsRoute,
    exceptionDetailRoute,
    providersRoute,
    periodsRoute,
    periodDetailRoute,
    reportsRoute,
    teamRoute,
    auditRoute,
    settingsRoute,
  ]),
])

export const router = createRouter({ routeTree })

declare module '@tanstack/react-router' {
  interface Register {
    router: typeof router
  }
}
