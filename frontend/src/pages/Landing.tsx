import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { ApiError, apiPost } from '../lib/api'
import ForgotPasswordModal from '../auth/ForgotPasswordModal'

type Modal =
  | null
  | 'login'
  | 'register'
  | 'otp'
  | 'welcome'
  | 'forgot'

/**
 * Landing page (Figma: "Landing Page" frames) — dark hero + white auth modals.
 */
export default function Landing() {
  const [modal, setModal] = useState<Modal>(null)
  const [pendingEmail, setPendingEmail] = useState('')
  const [welcomeName, setWelcomeName] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const { login, register, verifyEmail } = useAuth()
  const navigate = useNavigate()

  const close = () => {
    setModal(null)
    setError('')
  }

  return (
    <div className="min-h-screen bg-neutral-950 text-white flex flex-col">
      {/* header */}
      <header className="flex items-center justify-between px-8 py-5">
        <div className="flex items-center gap-2">
          <span className="w-7 h-7 rounded-full bg-white grid place-items-center">
            <span className="text-neutral-950 text-sm font-bold">✓</span>
          </span>
          <span className="font-semibold tracking-tight">PaySplit</span>
        </div>
        <nav className="hidden md:flex items-center gap-8 text-sm text-white/70">
          <a href="#how" className="hover:text-white">How it works</a>
          <a href="#blog" className="hover:text-white">Blog</a>
          <a href="#contact" className="hover:text-white">Contact</a>
        </nav>
        <div className="flex items-center gap-3">
          <button
            onClick={() => setModal('login')}
            className="text-sm text-white/80 hover:text-white px-4 py-2"
          >
            Log in
          </button>
          <button
            onClick={() => setModal('register')}
            className="text-sm bg-blue-600 hover:bg-blue-500 px-5 py-2.5 rounded-lg font-medium"
          >
            Get Started
          </button>
        </div>
      </header>

      {/* hero */}
      <main className="flex-1 grid md:grid-cols-2 gap-10 px-8 pt-16 pb-24 max-w-6xl mx-auto w-full">
        <div className="self-center">
          <h1 className="text-4xl md:text-5xl font-bold leading-[1.1] tracking-tight">
            We automate salary partitions that ignite financial clarity.
          </h1>
          <p className="mt-5 text-white/60 max-w-md">
            Receive your salary once. PaySplit routes it to savings, bills and the
            people you support — automatically, every pay cycle.
          </p>
          <div className="mt-8 flex gap-3">
            <button
              onClick={() => setModal('register')}
              className="bg-blue-600 hover:bg-blue-500 px-6 py-3 rounded-lg font-medium"
            >
              Start splitting →
            </button>
            <button
              onClick={() => setModal('login')}
              className="border border-white/20 hover:border-white/40 px-6 py-3 rounded-lg"
            >
              Log in
            </button>
          </div>
          <div className="mt-8 flex gap-3 text-xs text-white/50">
            <span className="border border-white/15 rounded-full px-4 py-2">App Store</span>
            <span className="border border-white/15 rounded-full px-4 py-2">Google Play</span>
          </div>
        </div>

        {/* dashboard mock */}
        <div className="self-center bg-white rounded-2xl p-5 text-neutral-900 shadow-2xl rotate-1">
          <div className="flex justify-between items-center text-xs text-neutral-500">
            <span className="font-semibold text-neutral-900">PaySplit</span>
            <span>Dashboard</span>
          </div>
          <div className="mt-4 grid grid-cols-2 gap-3">
            {[
              ['Salary Balance', '₦850,000'],
              ['In Wallets', '₦1,610,000'],
              ['Split Allocation', '₦612,500'],
              ['Next Split', 'Nov 25'],
            ].map(([label, value]) => (
              <div key={label} className="bg-neutral-50 rounded-xl p-3 border border-neutral-100">
                <div className="text-[11px] text-neutral-500">{label}</div>
                <div className="text-lg font-semibold">{value}</div>
              </div>
            ))}
          </div>
          <div className="mt-3 h-24 rounded-xl bg-gradient-to-r from-blue-50 to-emerald-50 border border-neutral-100 flex items-end p-3 gap-1">
            {[40, 65, 50, 80, 60, 90, 70].map((h, i) => (
              <div key={i} className="flex-1 bg-blue-500/70 rounded-sm" style={{ height: `${h}%` }} />
            ))}
          </div>
        </div>
      </main>

      {modal === 'login' && (
        <AuthModal title="Welcome back!" subtitle="Thanks for coming back to PaySplit."
          error={error} busy={busy}
          onClose={close}
          footer={<>Don't have an account?{' '}
            <button className="text-blue-600 font-medium" onClick={() => setModal('register')}>Sign up</button></>}
          fields={[
            { name: 'email', label: 'Enter your email', type: 'email' },
            { name: 'password', label: 'Enter password', type: 'password' },
          ]}
          extra={
            <div className="flex justify-between text-xs text-neutral-500">
              <label className="flex items-center gap-1.5">
                <input type="checkbox" defaultChecked /> Remember for 30 days
              </label>
              <button type="button" className="text-blue-600" onClick={() => setModal('forgot')}>
                Forgot password?
              </button>
            </div>
          }
          submitLabel="Continue"
          onSubmit={async (values) => {
            setBusy(true); setError('')
            try {
              const res = await login(values.email, values.password)
              if (res.requires_verification) {
                setPendingEmail(values.email)
                setModal('otp')
              } else {
                navigate('/dashboard')
              }
            } catch (e) {
              setError(e instanceof ApiError ? e.message : 'Login failed')
            } finally { setBusy(false) }
          }}
        />
      )}

      {modal === 'forgot' && (
        <ForgotPasswordModal onClose={close} onDone={() => setModal('login')} />
      )}

      {modal === 'register' && (
        <AuthModal title="Create an account"
          subtitle="Create an account to start automating your salary splits."
          error={error} busy={busy} onClose={close}
          footer={<>Already have an account?{' '}
            <button className="text-blue-600 font-medium" onClick={() => setModal('login')}>Log in</button></>}
          fields={[
            { name: 'first_name', label: 'First name', type: 'text', half: true },
            { name: 'last_name', label: 'Last name', type: 'text', half: true },
            { name: 'email', label: 'Enter email', type: 'email' },
            {
              name: 'password', label: 'Enter password', type: 'password',
              hint: 'At least 8 characters, with at least one letter and one number',
            },
          ]}
          submitLabel="Continue"
          onSubmit={async (values) => {
            setBusy(true); setError('')
            try {
              await register({
                first_name: values.first_name,
                last_name: values.last_name,
                email: values.email,
                password: values.password,
                confirm_password: values.password,
              })
              setPendingEmail(values.email)
              setModal('otp')
            } catch (e) {
              setError(e instanceof ApiError ? e.message : 'Registration failed')
            } finally { setBusy(false) }
          }}
        />
      )}

      {modal === 'otp' && (
        <OtpModal
          email={pendingEmail}
          error={error} busy={busy}
          onClose={close}
          onVerify={async (code) => {
            setBusy(true); setError('')
            try {
              const res = await verifyEmail(pendingEmail, code)
              setWelcomeName(res.user.first_name)
              setModal('welcome')
            } catch (e) {
              setError(e instanceof ApiError ? e.message : 'Invalid code')
            } finally { setBusy(false) }
          }}
          onResend={async () => {
            await apiPost('/auth/resend-code', { email: pendingEmail })
          }}
        />
      )}

      {modal === 'welcome' && (
        <div className="fixed inset-0 bg-black/60 grid place-items-center p-4 z-50">
          <div className="bg-white text-neutral-900 rounded-2xl w-full max-w-md p-8 text-center">
            <div className="w-16 h-16 mx-auto rounded-full bg-blue-600 grid place-items-center text-white text-2xl">✓</div>
            <h2 className="mt-4 text-xl font-semibold">Welcome to PaySplit, {welcomeName}</h2>
            <p className="mt-1 text-sm text-neutral-500">
              Your journey to financial freedom starts today — let's set up your account.
            </p>
            <div className="mt-6 text-left bg-neutral-50 rounded-xl p-4 space-y-3 border border-neutral-100">
              <div className="flex items-center justify-between text-sm">
                <span>Profile & Identity Verification</span>
                <span className="text-emerald-600 text-xs font-medium">Done</span>
              </div>
              <div className="flex items-center justify-between text-sm">
                <span>Setup Checklist</span>
                <span className="text-xs font-medium text-blue-600">Next</span>
              </div>
            </div>
            <div className="mt-6 flex gap-3">
              <button onClick={() => navigate('/dashboard')}
                className="flex-1 border border-neutral-200 rounded-lg py-2.5 text-sm">
                Go to dashboard
              </button>
              <button onClick={() => navigate('/kyc')}
                className="flex-1 bg-blue-600 hover:bg-blue-500 text-white rounded-lg py-2.5 text-sm font-medium">
                Continue setup
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

/* ---------- modal primitives ---------- */

interface FieldDef {
  name: string
  label: string
  type: string
  half?: boolean
  hint?: string
}

function AuthModal({
  title, subtitle, fields, extra, footer, submitLabel, onSubmit,
  onClose, error, busy,
}: {
  title: string
  subtitle: string
  fields: FieldDef[]
  extra?: React.ReactNode
  footer: React.ReactNode
  submitLabel: string
  onSubmit: (values: Record<string, string>) => Promise<void>
  onClose: () => void
  error: string
  busy: boolean
}) {
  return (
    <div className="fixed inset-0 bg-black/60 grid place-items-center p-4 z-50" onClick={onClose}>
      <div
        className="bg-white text-neutral-900 rounded-2xl w-full max-w-md p-7 relative"
        onClick={(e) => e.stopPropagation()}
      >
        <button onClick={onClose} className="absolute right-4 top-3 text-neutral-400 hover:text-neutral-700">✕</button>
        <div className="w-9 h-9 rounded-full bg-neutral-900 grid place-items-center text-white text-sm font-bold">✓</div>
        <h2 className="mt-4 text-lg font-semibold">{title}</h2>
        <p className="text-sm text-neutral-500">{subtitle}</p>
        {error && (
          <div className="mt-3 text-sm text-red-600 bg-red-50 border border-red-100 rounded-lg px-3 py-2">
            {error}
          </div>
        )}
        <form
          className="mt-5 space-y-3"
          onSubmit={(e) => {
            e.preventDefault()
            const data = Object.fromEntries(new FormData(e.currentTarget).entries())
            onSubmit(Object.fromEntries(Object.entries(data).map(([k, v]) => [k, String(v)])))
          }}
        >
          <div className="grid grid-cols-2 gap-3">
            {fields.map((f) => (
              <div key={f.name} className={f.half ? '' : 'col-span-2'}>
                <label className="text-xs font-medium text-neutral-600">{f.label}</label>
                <input
                  name={f.name}
                  type={f.type}
                  required
                  minLength={f.name === 'password' ? 8 : undefined}
                  className="mt-1 w-full border border-neutral-200 rounded-lg px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                  placeholder={f.label}
                />
                {f.hint && (
                  <p className="mt-1 text-[11px] text-neutral-400">{f.hint}</p>
                )}
              </div>
            ))}
          </div>
          {extra}
          <button
            disabled={busy}
            className="w-full bg-blue-600 hover:bg-blue-500 disabled:opacity-60 text-white rounded-lg py-2.5 text-sm font-medium"
          >
            {busy ? 'Please wait…' : submitLabel}
          </button>
        </form>
        <p className="mt-4 text-center text-sm text-neutral-500">{footer}</p>
      </div>
    </div>
  )
}

function OtpModal({
  email, onVerify, onResend, onClose, error, busy,
}: {
  email: string
  onVerify: (code: string) => Promise<void>
  onResend: () => Promise<void>
  onClose: () => void
  error: string
  busy: boolean
}) {
  const [code, setCode] = useState('')
  return (
    <div className="fixed inset-0 bg-black/60 grid place-items-center p-4 z-50" onClick={onClose}>
      <div className="bg-white text-neutral-900 rounded-2xl w-full max-w-md p-7" onClick={(e) => e.stopPropagation()}>
        <button onClick={onClose} className="float-right text-neutral-400 hover:text-neutral-700">✕</button>
        <div className="w-9 h-9 rounded-full bg-neutral-900 grid place-items-center text-white text-sm font-bold">✓</div>
        <h2 className="mt-4 text-lg font-semibold">Please check your email</h2>
        <p className="text-sm text-neutral-500">We sent a code to {email}</p>
        {error && (
          <div className="mt-3 text-sm text-red-600 bg-red-50 border border-red-100 rounded-lg px-3 py-2">
            {error}
          </div>
        )}
        <input
          value={code}
          onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
          inputMode="numeric"
          placeholder="1 8 4 2 6 8"
          className="mt-5 w-full text-center tracking-[0.6em] text-xl border border-neutral-200 rounded-lg px-3 py-3 focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
        <button
          disabled={busy || code.length !== 6}
          onClick={() => onVerify(code)}
          className="mt-4 w-full bg-blue-600 hover:bg-blue-500 disabled:opacity-60 text-white rounded-lg py-2.5 text-sm font-medium"
        >
          {busy ? 'Verifying…' : 'Continue'}
        </button>
        <p className="mt-4 text-center text-xs text-neutral-500">
          Didn't receive a code?{' '}
          <button className="text-blue-600" onClick={() => onResend()}>Resend</button>
        </p>
      </div>
    </div>
  )
}
