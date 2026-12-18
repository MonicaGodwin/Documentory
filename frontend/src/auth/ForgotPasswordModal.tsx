import { useState } from 'react'
import { ApiError, apiPost } from '../lib/api'

type Step = 'email' | 'code' | 'done'

/**
 * Two-step password reset: request a code by email, then set a new password.
 * Shared by the customer login (Landing) and the admin login (AdminApp).
 * In dev the code falls back to the server log, same as the OTP flow.
 */
export default function ForgotPasswordModal({
  onClose,
  onDone,
}: {
  onClose: () => void
  onDone: () => void
}) {
  const [step, setStep] = useState<Step>('email')
  const [email, setEmail] = useState('')
  const [code, setCode] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const requestCode = async () => {
    setBusy(true)
    setError('')
    try {
      await apiPost('/auth/forgot-password', { email })
      setStep('code')
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not send the code')
    } finally {
      setBusy(false)
    }
  }

  const submitReset = async () => {
    setBusy(true)
    setError('')
    try {
      await apiPost('/auth/reset-password', {
        email,
        code,
        new_password: newPassword,
      })
      setStep('done')
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Reset failed')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="fixed inset-0 bg-black/60 grid place-items-center p-4 z-50" onClick={onClose}>
      <div
        className="bg-white text-neutral-900 rounded-2xl w-full max-w-md p-7 relative"
        onClick={(e) => e.stopPropagation()}
      >
        <button
          onClick={onClose}
          className="absolute right-4 top-3 text-neutral-400 hover:text-neutral-700"
        >
          ✕
        </button>

        {step === 'email' && (
          <>
            <h2 className="text-lg font-semibold">Reset your password</h2>
            <p className="mt-1 text-sm text-neutral-500">
              Enter the email you signed up with and we'll send you a 6-digit code.
            </p>
            {error && (
              <div className="mt-3 text-sm text-red-600 bg-red-50 rounded-lg px-3 py-2">{error}</div>
            )}
            <form
              className="mt-5 space-y-3"
              onSubmit={(e) => {
                e.preventDefault()
                requestCode()
              }}
            >
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="w-full border border-neutral-200 rounded-lg px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
              <button
                disabled={busy}
                className="w-full bg-blue-600 hover:bg-blue-500 disabled:opacity-60 text-white rounded-lg py-2.5 text-sm font-medium"
              >
                {busy ? 'Sending…' : 'Send reset code'}
              </button>
            </form>
            <p className="mt-4 text-center text-sm text-neutral-500">
              <button className="text-blue-600 font-medium" onClick={onClose}>
                Back to sign in
              </button>
            </p>
          </>
        )}

        {step === 'code' && (
          <>
            <h2 className="text-lg font-semibold">Enter your code</h2>
            <p className="mt-1 text-sm text-neutral-500">
              We sent a code to <span className="font-medium">{email}</span>. It expires in 10
              minutes. <span className="text-neutral-400">(In dev it's in the server log.)</span>
            </p>
            {error && (
              <div className="mt-3 text-sm text-red-600 bg-red-50 rounded-lg px-3 py-2">{error}</div>
            )}
            <form
              className="mt-5 space-y-3"
              onSubmit={(e) => {
                e.preventDefault()
                submitReset()
              }}
            >
              <input
                inputMode="numeric"
                pattern="\d{6}"
                maxLength={6}
                required
                value={code}
                onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))}
                placeholder="6-digit code"
                className="w-full border border-neutral-200 rounded-lg px-3 py-2.5 text-sm tracking-[0.4em] text-center focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
              <input
                type="password"
                required
                minLength={8}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="New password"
                className="w-full border border-neutral-200 rounded-lg px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
              <p className="text-[11px] text-neutral-400">
                At least 8 characters, with at least one letter and one number
              </p>
              <button
                disabled={busy}
                className="w-full bg-blue-600 hover:bg-blue-500 disabled:opacity-60 text-white rounded-lg py-2.5 text-sm font-medium"
              >
                {busy ? 'Updating…' : 'Set new password'}
              </button>
            </form>
          </>
        )}

        {step === 'done' && (
          <div className="text-center py-4">
            <div className="w-12 h-12 mx-auto rounded-full bg-blue-600 text-white grid place-items-center text-xl">
              ✓
            </div>
            <h2 className="mt-4 text-lg font-semibold">Password updated</h2>
            <p className="mt-1 text-sm text-neutral-500">
              You can now sign in with your new password.
            </p>
            <button
              onClick={onDone}
              className="mt-5 w-full bg-blue-600 hover:bg-blue-500 text-white rounded-lg py-2.5 text-sm font-medium"
            >
              Back to sign in
            </button>
          </div>
        )}
      </div>
    </div>
  )
}
