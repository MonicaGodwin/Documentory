import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AuthProvider, useAuth } from './auth/AuthContext'
import { Component } from 'react'
import type { ReactNode } from 'react'
import Landing from './pages/Landing'
import Dashboard from './pages/Dashboard'
import Transactions from './pages/Transactions'
import Destinations from './pages/Destinations'
import WalletDetail from './pages/WalletDetail'
import BeneficiaryDetail from './pages/BeneficiaryDetail'
import SplitRules from './pages/SplitRules'
import Settings from './pages/Settings'
import Kyc from './pages/Kyc'
import AppLayout from './pages/AppLayout'
import AdminApp from './admin/AdminApp'
import AdminOverview from './admin/AdminOverview'
import AdminUsers, { AdminSettings, AdminUserDetailPage } from './admin/AdminUsers'

// Shared TanStack Query client — every page's useQuery depends on this being
// mounted above the router (App-level, so both customer and admin shells get it).
const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, staleTime: 15_000, refetchOnWindowFocus: false },
  },
})

/** Turns any render crash into a readable screen instead of a blank page. */
class ErrorBoundary extends Component<
  { children: ReactNode },
  { error: Error | null }
> {
  state = { error: null as Error | null }
  static getDerivedStateFromError(error: Error) {
    return { error }
  }
  render() {
    if (this.state.error) {
      return (
        <div className="min-h-screen bg-neutral-950 text-white grid place-items-center p-6 text-center">
          <div className="max-w-md">
            <div className="w-10 h-10 mx-auto rounded-full bg-red-600/20 border border-red-500 grid place-items-center">
              !
            </div>
            <h1 className="mt-4 text-lg font-semibold">Something went wrong</h1>
            <p className="mt-2 text-sm text-white/60 break-words">
              {this.state.error.message || String(this.state.error)}
            </p>
            <button
              onClick={() => this.setState({ error: null })}
              className="mt-5 bg-blue-600 hover:bg-blue-500 rounded-lg px-5 py-2.5 text-sm font-medium"
            >
              Try again
            </button>
            <button
              onClick={() => window.location.assign('/dashboard')}
              className="mt-3 block mx-auto text-xs text-white/50 underline"
            >
              Reload app
            </button>
          </div>
        </div>
      )
    }
    return this.props.children
  }
}

function Protected({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth()
  if (loading)
    return (
      <div className="min-h-screen grid place-items-center bg-neutral-950 text-white">
        Loading…
      </div>
    )
  if (!user) return <Navigate to="/" replace />
  return <>{children}</>
}

function HomeGate() {
  const { user, loading } = useAuth()
  if (loading) return null
  return user ? <Navigate to="/dashboard" replace /> : <Landing />
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
        <ErrorBoundary>
        <Routes>
          <Route path="/" element={<HomeGate />} />
          <Route
            element={
              <Protected>
                <AppLayout />
              </Protected>
            }
          >
            <Route path="/dashboard" element={<Dashboard />} />
            <Route path="/transactions" element={<Transactions />} />
            <Route path="/destination" element={<Destinations />} />
            <Route path="/destination/wallet/:id" element={<WalletDetail />} />
            <Route path="/destination/beneficiary/:id" element={<BeneficiaryDetail />} />
            <Route path="/split-rules" element={<SplitRules />} />
            <Route path="/settings" element={<Settings />} />
            <Route path="/kyc" element={<Kyc />} />
          </Route>
          {/* Admin — separate shell; backend also enforces role=admin */}
          <Route path="/admin" element={<AdminApp />}>
            <Route index element={<Navigate to="overview" replace />} />
            <Route path="overview" element={<AdminOverview />} />
            <Route path="users" element={<AdminUsers />} />
            <Route path="users/:id" element={<AdminUserDetailPage />} />
            <Route path="settings" element={<AdminSettings />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        </ErrorBoundary>
      </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  )
}
