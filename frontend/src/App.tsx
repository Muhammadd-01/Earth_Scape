import { lazy, Suspense, type ReactNode } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { ShieldAlert } from 'lucide-react'
import { useAuth } from './lib/auth'
import AppLayout from './components/layout/AppLayout'
import { NAV } from './components/layout/nav'
import { EmptyState, LoadingBlock } from './components/ui'
import { ErrorBoundary } from './components/ui/ErrorBoundary'
import { ForgotPasswordPage, LoginPage, RegisterPage, ResetPasswordPage } from './pages/Auth'
import { PrivacyPage } from './components/compliance'

const Overview = lazy(() => import('./pages/Overview'))
const Monitoring = lazy(() => import('./pages/Monitoring'))
const Explorer = lazy(() => import('./pages/Explorer'))
const Geo = lazy(() => import('./pages/Geo'))
const Ingestion = lazy(() => import('./pages/Ingestion'))
const Processing = lazy(() => import('./pages/Processing'))
const MachineLearning = lazy(() => import('./pages/MachineLearning'))
const Predictions = lazy(() => import('./pages/Predictions'))
const Anomalies = lazy(() => import('./pages/Anomalies'))
const Alerts = lazy(() => import('./pages/Alerts'))
const Reports = lazy(() => import('./pages/Reports'))
const Support = lazy(() => import('./pages/Support'))
const SystemMonitoring = lazy(() => import('./pages/SystemMonitoring'))
const UsersPage = lazy(() => import('./pages/Users'))
const SettingsPage = lazy(() => import('./pages/Settings'))

function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth()
  const loc = useLocation()
  if (loading) return <div className="flex h-full items-center justify-center"><div className="w-64"><LoadingBlock rows={3} /></div></div>
  if (!user) return <Navigate to="/login" replace state={{ from: loc.pathname + loc.search }} />
  return <>{children}</>
}

function Guard({ path, children }: { path: string; children: ReactNode }) {
  const { can } = useAuth()
  const item = NAV.find((n) => n.path === path)
  if (item && !can(item.permission)) {
    return <div className="card"><EmptyState icon={<ShieldAlert className="h-5 w-5" />} title="Access restricted" description={`Your role does not include access to ${item.label}. Contact an administrator if you need it.`} /></div>
  }
  return <ErrorBoundary resetKey={path}><Suspense fallback={<LoadingBlock rows={6} />}>{children}</Suspense></ErrorBoundary>
}

export default function App() {
  const pages: [string, ReactNode][] = [
    ['/', <Overview />], ['/monitoring', <Monitoring />], ['/explorer', <Explorer />], ['/geo', <Geo />],
    ['/ingestion', <Ingestion />], ['/processing', <Processing />], ['/ml', <MachineLearning />], ['/predictions', <Predictions />],
    ['/anomalies', <Anomalies />], ['/alerts', <Alerts />], ['/reports', <Reports />], ['/support', <Support />],
    ['/system', <SystemMonitoring />], ['/users', <UsersPage />], ['/settings', <SettingsPage />],
  ]
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />
      <Route path="/privacy" element={<PrivacyPage />} />
      <Route element={<RequireAuth><AppLayout /></RequireAuth>}>
        {pages.map(([path, el]) => <Route key={path} path={path} element={<Guard path={path}>{el}</Guard>} />)}
        <Route path="*" element={<div className="card"><EmptyState title="Page not found" description="The page you requested does not exist." /></div>} />
      </Route>
    </Routes>
  )
}
