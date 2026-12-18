import { useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { ApiError } from '../lib/api'
import ForgotPasswordModal from '../auth/ForgotPasswordModal'

/**
 * Admin area (Figma: "Admin Login", "Overview", "Manage Users").
 * Separate shell — customers can never reach it (backend enforces role too).
 */
export default function AdminApp() {
  const { user, loading } = useAuth()
  if (loading)
    return (
      <div className="min-h-screen grid place-items-center bg-neutral-100 text-neutral-500">
        Loading…
      </div>
    )
  if (!user || user.role !== 'admin') return <AdminLogin />
  return <AdminShell />
}

function AdminLogin() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [forgotOpen, setForgotOpen] = useState(false)

  return (
    <div className="min-h-screen bg-neutral-100 grid place-items-center p-4">
      <div className="bg-white rounded-2xl w-full max-w-md p-8 shadow-sm">
        <div className="w-9 h-9 rounded-full bg-blue-600 grid place-items-center text-white text-sm font-bold">
          ✓
        </div>
        <h1 className="mt-5 text-lg font-semibold text-center">Welcome back!</h1>
        <p className="text-sm text-neutral-500 text-center mt-1">
          Please enter your details to log in to your account
        </p>
        {error && (
          <div className="mt-4 text-sm text-red-600 bg-red-50 rounded-lg px-3 py-2">{error}</div>
        )}
        <form
          className="mt-6 space-y-3"
          onSubmit={async (e) => {
            e.preventDefault()
            setBusy(true)
            setError('')
            const fd = new FormData(e.currentTarget)
            try {
              const res = await login(String(fd.get('email')), String(fd.get('password')))
              if (res.user.role !== 'admin') {
                setError('This account is not an administrator.')
                return
              }
              navigate('/admin/overview')
            } catch (err) {
              setError(err instanceof ApiError ? err.message : 'Login failed')
            } finally {
              setBusy(false)
            }
          }}
        >
          <div>
            <label className="text-xs font-medium text-neutral-600">Email</label>
            <input
              name="email" type="email" required placeholder="Enter your email"
              className="mt-1 w-full border border-neutral-200 rounded-lg px-3 py-2.5 text-sm"
            />
          </div>
          <div>
            <label className="text-xs font-medium text-neutral-600">Password</label>
            <input
              name="password" type="password" required placeholder="••••••••"
              className="mt-1 w-full border border-neutral-200 rounded-lg px-3 py-2.5 text-sm"
            />
          </div>
          <div className="flex justify-between text-xs text-neutral-500">
            <label className="flex items-center gap-1.5">
              <input type="checkbox" defaultChecked /> Remember for 30 days
            </label>
            <button
              type="button"
              className="text-blue-600"
              onClick={() => setForgotOpen(true)}
            >
              Forgot password?
            </button>
          </div>
          <button
            disabled={busy}
            className="w-full bg-blue-600 text-white rounded-lg py-2.5 text-sm font-medium disabled:opacity-60"
          >
            {busy ? 'Signing in…' : 'Confirm'}
          </button>
        </form>
        <div className="mt-6 flex justify-between text-[11px] text-neutral-400">
          <span>PaySplit 2026 · Terms of Use · Privacy Policies</span>
          <span>🌐 English</span>
        </div>
      </div>
      {forgotOpen && (
        <ForgotPasswordModal
          onClose={() => setForgotOpen(false)}
          onDone={() => setForgotOpen(false)}
        />
      )}
    </div>
  )
}

function AdminShell() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const initials = `${user?.first_name?.[0] ?? ''}${user?.last_name?.[0] ?? ''}`.toUpperCase()

  return (
    <div className="min-h-screen bg-neutral-50 text-neutral-900">
      <header className="sticky top-0 z-40 bg-white border-b border-neutral-200">
        <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <span className="w-7 h-7 rounded-full bg-blue-600 grid place-items-center text-white text-xs font-bold">
              ✓
            </span>
            <span className="font-semibold tracking-tight">PaySplit</span>
            <span className="ml-2 text-[10px] bg-neutral-900 text-white px-2 py-0.5 rounded">
              ADMIN
            </span>
          </div>
          <nav className="flex items-center gap-1">
            <NavLink
              to="/admin/overview"
              className={({ isActive }) =>
                `px-4 py-2 text-sm rounded-lg ${isActive ? 'text-blue-600 font-medium bg-blue-50' : 'text-neutral-600 hover:bg-neutral-100'}`
              }
            >
              Overview
            </NavLink>
            <NavLink
              to="/admin/users"
              className={({ isActive }) =>
                `px-4 py-2 text-sm rounded-lg ${isActive ? 'text-blue-600 font-medium bg-blue-50' : 'text-neutral-600 hover:bg-neutral-100'}`
              }
            >
              Manage Users
            </NavLink>
            <NavLink
              to="/admin/settings"
              className={({ isActive }) =>
                `px-4 py-2 text-sm rounded-lg ${isActive ? 'text-blue-600 font-medium bg-blue-50' : 'text-neutral-600 hover:bg-neutral-100'}`
              }
            >
              Settings
            </NavLink>
          </nav>
          <div className="flex items-center gap-3">
            <span className="text-neutral-400" aria-hidden>🔔</span>
            <div className="flex items-center gap-2 text-sm">
              <span className="w-8 h-8 rounded-full bg-blue-100 text-blue-700 grid place-items-center text-xs font-semibold">
                {initials}
              </span>
              <span className="hidden sm:block">{user?.first_name}</span>
              <button
                onClick={() => {
                  logout()
                  navigate('/admin')
                }}
                className="text-xs text-neutral-400 hover:text-red-500 ml-1"
                title="Log out"
              >
                ⎋
              </button>
            </div>
          </div>
        </div>
      </header>
      <main className="max-w-7xl mx-auto px-6 py-6">
        <Outlet />
      </main>
    </div>
  )
}
