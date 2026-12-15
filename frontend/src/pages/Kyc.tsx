import { useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, apiGet, apiPost } from '../lib/api'
import { useAuth } from '../auth/AuthContext'

type Step = 0 | 1 | 2 | 3 // profile → identity → liveness → done

const STEPS = ['Profile Basics', 'Identity Verification', 'Biometric Liveness']

/**
 * KYC wizard — matches Figma "KYC" frames:
 * left stepper, right form; BVN or NIN; selfie liveness; approval modal.
 */
export default function Kyc() {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const { refreshUser } = useAuth()

  const [step, setStep] = useState<Step>(0)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [identifierMasked, setIdentifierMasked] = useState('')
  const [method, setMethod] = useState<'bvn' | 'nin'>('bvn')
  const [approved, setApproved] = useState(false)
  const fileRef = useRef<HTMLInputElement>(null)
  const [selfieData, setSelfieData] = useState<string | null>(null)

  const { data: kyc } = useQuery({
    queryKey: ['kyc-status'],
    queryFn: () =>
      apiGet<{
        kyc_status: string
        method: string | null
        identifier_masked: string | null
        liveness_completed: boolean
        virtual_account: unknown
        can_disburse: boolean
      }>('/kyc/status'),
  })

  const isApproved = approved || kyc?.kyc_status === 'approved'

  const onSelfie = (file: File) => {
    const reader = new FileReader()
    reader.onload = () => {
      const result = String(reader.result)
      setSelfieData(result.split(',')[1] ?? '') // strip data: prefix
    }
    reader.readAsDataURL(file)
  }

  return (
    <div className="space-y-5">
      <div className="flex justify-between items-start">
        <div>
          <h1 className="text-lg font-semibold">Complete KYC</h1>
          <p className="text-xs text-neutral-400">Finish verifying to start</p>
        </div>
        <button
          onClick={() => navigate('/dashboard')}
          className="text-xs text-neutral-400 hover:text-neutral-600"
        >
          Skip for now →
        </button>
      </div>

      {isApproved && !approved && (
        <div className="bg-white border border-neutral-200 rounded-xl p-10 text-center max-w-lg mx-auto">
          <div className="w-14 h-14 mx-auto rounded-full bg-emerald-500 grid place-items-center text-white text-xl">✓</div>
          <h2 className="mt-4 text-lg font-semibold">You're already verified</h2>
          <p className="text-sm text-neutral-500 mt-1">
            Your identity is confirmed — full financial features are unlocked.
          </p>
          <button
            onClick={() => navigate('/dashboard')}
            className="mt-5 bg-blue-600 text-white rounded-lg px-6 py-2.5 text-sm font-medium"
          >
            Go to Dashboard
          </button>
        </div>
      )}

      <div className={`grid md:grid-cols-3 gap-5 ${isApproved && !approved ? 'hidden' : ''}`}>
        {/* stepper */}
        <div className="bg-white border border-neutral-200 rounded-xl p-5 h-fit">
          <ol className="space-y-5">
            {STEPS.map((label, i) => {
              const state = step > i ? 'done' : step === i ? 'current' : 'todo'
              return (
                <li key={label} className="flex gap-3 items-start">
                  <span
                    className={`w-7 h-7 rounded-full grid place-items-center text-xs shrink-0 ${
                      state === 'done'
                        ? 'bg-blue-600 text-white'
                        : state === 'current'
                          ? 'bg-blue-50 text-blue-600 border border-blue-600'
                          : 'bg-neutral-100 text-neutral-400'
                    }`}
                  >
                    {state === 'done' ? '✓' : i + 1}
                  </span>
                  <div>
                    <div className={`text-sm ${state === 'todo' ? 'text-neutral-400' : 'font-medium'}`}>
                      {label}
                    </div>
                    {state === 'current' && (
                      <div className="text-[11px] text-neutral-400">In progress</div>
                    )}
                  </div>
                </li>
              )
            })}
          </ol>
          <p className="mt-6 text-[11px] text-neutral-400">
            We'll use this for verification and messages about your account.
          </p>
        </div>

        {/* form panel */}
        <div className="md:col-span-2 bg-white border border-neutral-200 rounded-xl p-6">
          {error && (
            <div className="mb-4 text-sm text-red-600 bg-red-50 border border-red-100 rounded-lg px-3 py-2">
              {error}
            </div>
          )}

          {step === 0 && (
            <form
              onSubmit={async (e) => {
                e.preventDefault()
                setBusy(true)
                setError('')
                const fd = new FormData(e.currentTarget)
                try {
                  await apiPost('/kyc/profile', {
                    country: fd.get('country'),
                    phone: fd.get('phone'),
                    expected_salary_day: fd.get('salary_day')
                      ? Number(fd.get('salary_day'))
                      : null,
                  })
                  setStep(1)
                } catch (err) {
                  setError(err instanceof ApiError ? err.message : 'Save failed')
                } finally {
                  setBusy(false)
                }
              }}
              className="space-y-4 max-w-md"
            >
              <div>
                <label className="text-xs font-medium text-neutral-600">Country</label>
                <select name="country" defaultValue="NG" className="mt-1 w-full border border-neutral-200 rounded-lg px-3 py-2.5 text-sm">
                  <option value="NG">🇳🇬 Nigeria</option>
                  <option value="GH">🇬🇭 Ghana</option>
                  <option value="KE">🇰🇪 Kenya</option>
                  <option value="US">🇺🇸 United States</option>
                  <option value="GB">🇬🇧 United Kingdom</option>
                </select>
              </div>
              <div>
                <label className="text-xs font-medium text-neutral-600">Mobile Phone Number</label>
                <input
                  name="phone" required placeholder="+234 801 234 5678"
                  className="mt-1 w-full border border-neutral-200 rounded-lg px-3 py-2.5 text-sm"
                />
                <p className="text-[11px] text-neutral-400 mt-1">
                  We'll use this number for verification and messages about your account.
                </p>
              </div>
              <div>
                <label className="text-xs font-medium text-neutral-600">Expected Salary Day (1–31)</label>
                <input
                  name="salary_day" type="number" min="1" max="31" placeholder="e.g. 25"
                  className="mt-1 w-full border border-neutral-200 rounded-lg px-3 py-2.5 text-sm"
                />
              </div>
              <button disabled={busy} className="w-full bg-blue-600 text-white rounded-lg py-2.5 text-sm font-medium disabled:opacity-60">
                {busy ? 'Saving…' : 'Continue'}
              </button>
            </form>
          )}

          {step === 1 && (
            <form
              onSubmit={async (e) => {
                e.preventDefault()
                setBusy(true)
                setError('')
                const fd = new FormData(e.currentTarget)
                try {
                  const res = await apiPost<{ identifier_masked: string }>('/kyc/verify-identity', {
                    method,
                    identifier: fd.get('identifier'),
                  })
                  setIdentifierMasked(res.identifier_masked)
                  setStep(2)
                } catch (err) {
                  setError(err instanceof ApiError ? err.message : 'Verification failed')
                } finally {
                  setBusy(false)
                }
              }}
              className="space-y-4 max-w-md"
            >
              <div>
                <label className="text-xs font-medium text-neutral-600">
                  Select Verification Method
                </label>
                <div className="mt-1 grid grid-cols-2 gap-3">
                  {(
                    [
                      ['bvn', 'Verify with BVN', 'Bank Verification Number'],
                      ['nin', 'Verify with NIN', 'National Identity Number'],
                    ] as const
                  ).map(([val, title, sub]) => (
                    <button
                      key={val}
                      type="button"
                      onClick={() => setMethod(val)}
                      className={`text-left border rounded-xl p-3 ${
                        method === val ? 'border-blue-600 ring-1 ring-blue-600 bg-blue-50/40' : 'border-neutral-200'
                      }`}
                    >
                      <div className="flex justify-between items-center text-sm">
                        <span className="font-medium">{title}</span>
                        <span
                          className={`w-4 h-4 rounded-full border-2 ${
                            method === val ? 'border-blue-600 bg-blue-600/20' : 'border-neutral-300'
                          }`}
                        />
                      </div>
                      <div className="text-[11px] text-neutral-500 mt-1">{sub}</div>
                    </button>
                  ))}
                </div>
              </div>
              <div>
                <label className="text-xs font-medium text-neutral-600">
                  {method === 'bvn' ? 'Bank Verification Number' : 'National Identification Number'} (11 digits)
                </label>
                <input
                  name="identifier" required pattern="\d{11}" maxLength={11} inputMode="numeric"
                  placeholder="e.g. 22222222222"
                  className="mt-1 w-full border border-neutral-200 rounded-lg px-3 py-2.5 text-sm tracking-widest"
                />
                <p className="text-[11px] text-neutral-400 mt-1">
                  The {method.toUpperCase()} confirms your identity. We'll use it for verification
                  and to help us process your account.
                </p>
              </div>
              <div className="flex gap-3">
                <button type="button" onClick={() => setStep(0)}
                  className="flex-1 border border-neutral-200 rounded-lg py-2.5 text-sm">
                  ← Back
                </button>
                <button disabled={busy} className="flex-1 bg-blue-600 text-white rounded-lg py-2.5 text-sm font-medium disabled:opacity-60">
                  {busy ? 'Verifying…' : `Verify ${method.toUpperCase()}`}
                </button>
              </div>
            </form>
          )}

          {step === 2 && (
            <div className="max-w-md mx-auto text-center space-y-4">
              <h2 className="font-semibold">Biometric Liveness Verification</h2>
              <p className="text-sm text-neutral-500">
                Check and position your face within the frame.
              </p>
              {identifierMasked && (
                <p className="text-xs text-neutral-400">
                  Verifying {method.toUpperCase()}: <span className="font-mono">{identifierMasked}</span>
                </p>
              )}
              <div className="relative w-56 h-56 mx-auto rounded-full overflow-hidden border-4 border-blue-500 bg-neutral-100 grid place-items-center">
                {selfieData ? (
                  <img
                    src={`data:image/jpeg;base64,${selfieData}`}
                    alt="Your selfie"
                    className="w-full h-full object-cover"
                  />
                ) : (
                  <span className="text-4xl">📷</span>
                )}
                <div className="absolute inset-0 rounded-full ring-8 ring-black/10 pointer-events-none" />
              </div>
              <p className="text-xs text-neutral-400">Position face inside the frame</p>
              <input
                ref={fileRef}
                type="file"
                accept="image/*"
                capture="user"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0]
                  if (f) onSelfie(f)
                }}
              />
              <div className="flex gap-3">
                <button type="button" onClick={() => setStep(1)}
                  className="flex-1 border border-neutral-200 rounded-lg py-2.5 text-sm">
                  ← Back
                </button>
                <button
                  onClick={async () => {
                    if (!selfieData) {
                      fileRef.current?.click()
                      return
                    }
                    setBusy(true)
                    setError('')
                    try {
                      await apiPost('/kyc/liveness', { selfie_image: selfieData })
                      setApproved(true)
                      await refreshUser()
                      qc.invalidateQueries({ queryKey: ['kyc-status'] })
                      qc.invalidateQueries({ queryKey: ['dashboard'] })
                    } catch (err) {
                      setError(err instanceof ApiError ? err.message : 'Liveness check failed')
                      setSelfieData(null)
                    } finally {
                      setBusy(false)
                    }
                  }}
                  disabled={busy}
                  className="flex-1 bg-blue-600 text-white rounded-lg py-2.5 text-sm font-medium disabled:opacity-60"
                >
                  {busy ? 'Checking…' : selfieData ? 'Submit & Take shot' : 'Take shot'}
                </button>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* approval modal */}
      {approved && (
        <div className="fixed inset-0 bg-black/50 grid place-items-center p-4 z-50">
          <div className="bg-white rounded-2xl w-full max-w-md p-8 text-center">
            <div className="w-16 h-16 mx-auto rounded-full bg-blue-600 grid place-items-center text-white text-2xl">
              ✓
            </div>
            <h2 className="mt-4 text-xl font-semibold">Identity Approved!</h2>
            <p className="text-sm text-neutral-500 mt-1">
              You're verified! You now have full access to PaySplit features.
            </p>
            <button
              onClick={() => navigate('/dashboard')}
              className="mt-6 w-full bg-blue-600 text-white rounded-lg py-2.5 text-sm font-medium"
            >
              Continue to Setup Checklist
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
