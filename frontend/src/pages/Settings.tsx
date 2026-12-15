import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ApiError, apiGet, apiPost } from '../lib/api'
import { useAuth } from '../auth/AuthContext'
import { naira } from '../lib/format'

export default function Settings() {
  const { user, refreshUser } = useAuth()
  const [saved, setSaved] = useState('')
  const [error, setError] = useState('')

  const { data: kyc } = useQuery({
    queryKey: ['kyc-status'],
    queryFn: () =>
      apiGet<{
        kyc_status: string
        method: string | null
        identifier_masked: string | null
        virtual_account: { bank_name: string; account_number: string; account_name: string; status: string } | null
        can_disburse: boolean
      }>('/kyc/status'),
  })
  const { data: wallets } = useQuery({
    queryKey: ['wallets'],
    queryFn: () => apiGet<{ wallets: { id: string; name: string; category: string; balance_minor: number; accent_color: string }[] }>('/wallets'),
  })

  useEffect(() => {
    if (saved) {
      const t = setTimeout(() => setSaved(''), 2500)
      return () => clearTimeout(t)
    }
  }, [saved])

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-lg font-semibold">Profile & Setting</h1>
        <p className="text-xs text-neutral-400">Dashboard / Profile & Setting</p>
      </div>
      {saved && <div className="text-sm text-emerald-600 bg-emerald-50 rounded-lg px-4 py-2">{saved}</div>}
      {error && <div className="text-sm text-red-600 bg-red-50 rounded-lg px-4 py-2">{error}</div>}

      <div className="grid lg:grid-cols-3 gap-4">
        {/* left column */}
        <div className="space-y-4">
          <div className="bg-white border border-neutral-200 rounded-xl p-5">
            <div className="flex items-center gap-3">
              <span className="w-12 h-12 rounded-full bg-blue-100 text-blue-700 grid place-items-center font-semibold">
                {user?.first_name?.[0]}
                {user?.last_name?.[0]}
              </span>
              <div>
                <div className="font-medium">
                  {user?.first_name} {user?.last_name}
                </div>
                <div className="text-xs text-neutral-400">
                  Tier {kyc?.can_disburse ? 2 : 1} ·{' '}
                  <span className={kyc?.can_disburse ? 'text-emerald-600' : 'text-amber-600'}>
                    {user?.kyc_status?.replace('_', ' ')}
                  </span>
                </div>
              </div>
            </div>
            <div className="mt-4 text-xs text-neutral-500 space-y-1">
              <div className="flex justify-between">
                <span>Account ID</span>
                <span className="font-mono">{user?.id.slice(0, 8).toUpperCase()}</span>
              </div>
              <div className="flex justify-between">
                <span>Email</span>
                <span>{user?.email}</span>
              </div>
            </div>
          </div>

          {/* salary account */}
          <div className="bg-white border border-neutral-200 rounded-xl p-5">
            <div className="text-xs text-neutral-500">Account Details</div>
            {kyc?.virtual_account ? (
              <div className="mt-2 space-y-1.5">
                <div className="flex justify-between items-center">
                  <span className="text-xl font-semibold tracking-wide">
                    {kyc.virtual_account.account_number}
                  </span>
                  <button
                    className="text-neutral-300 hover:text-neutral-600"
                    onClick={() => {
                      navigator.clipboard.writeText(kyc.virtual_account!.account_number)
                    }}
                    title="Copy"
                  >
                    ⧉
                  </button>
                </div>
                <div className="text-xs text-neutral-500">{kyc.virtual_account.account_name}</div>
                <div className="text-xs text-neutral-500">
                  {kyc.virtual_account.bank_name} / PaySplit
                </div>
                <div className="text-[10px] text-emerald-600">
                  Status: {kyc.virtual_account.status}
                </div>
              </div>
            ) : (
              <div className="mt-2 text-sm text-neutral-400">
                Salary account not provisioned yet.{' '}
                <a href="/kyc" className="text-blue-600">Complete KYC →</a>
              </div>
            )}
          </div>

          {/* wallets mini list */}
          <div className="bg-white border border-neutral-200 rounded-xl p-5">
            <div className="text-xs text-neutral-500 mb-2">Wallets</div>
            {(wallets?.wallets ?? []).map((w) => (
              <div key={w.id} className="flex items-center gap-2 py-1.5 text-sm">
                <span className="w-6 h-6 rounded" style={{ background: w.accent_color }} />
                <span className="flex-1">{w.name}</span>
                <span className="font-medium">{naira(w.balance_minor)}</span>
              </div>
            ))}
            {(wallets?.wallets ?? []).length === 0 && (
              <div className="text-xs text-neutral-400">No wallets yet.</div>
            )}
          </div>

          <div className="bg-white border border-neutral-200 rounded-xl p-5 text-sm">
            <div className="font-medium">Here to help</div>
            <p className="text-xs text-neutral-500 mt-1">
              Questions about your account? The support team is here.
            </p>
            <button className="text-blue-600 text-xs mt-2">Contact support →</button>
          </div>
        </div>

        {/* right column */}
        <div className="lg:col-span-2 space-y-4">
          <form
            className="bg-white border border-neutral-200 rounded-xl p-5 space-y-3"
            onSubmit={async (e) => {
              e.preventDefault()
              setError('')
              const fd = new FormData(e.currentTarget)
              try {
                await apiPost('/kyc/profile', {
                  country: fd.get('country') || user?.country || 'NG',
                  phone: fd.get('phone') || user?.phone || '+2348000000000',
                  expected_salary_day: fd.get('salary_day')
                    ? Number(fd.get('salary_day'))
                    : user?.expected_salary_day,
                })
                await refreshUser()
                setSaved('Profile saved')
              } catch (err) {
                setError(err instanceof ApiError ? err.message : 'Save failed')
              }
            }}
          >
            <h2 className="text-sm font-semibold">Personal details</h2>
            <div className="grid sm:grid-cols-2 gap-3 text-sm">
              <Field label="First name" name="first_name" defaultValue={user?.first_name} disabled />
              <Field label="Last name" name="last_name" defaultValue={user?.last_name} disabled />
              <Field label="Email address" name="email" defaultValue={user?.email} disabled />
              <Field label="Phone Number" name="phone" defaultValue={user?.phone ?? ''} placeholder="+234 801 234 5678" />
            </div>

            <h2 className="text-sm font-semibold pt-2">Salary Income Source</h2>
            <div className="grid sm:grid-cols-3 gap-3 text-sm">
              <Field label="Employer" name="employer" defaultValue="Talent Nation" />
              <Field label="Expected Salary Day" name="salary_day" type="number"
                defaultValue={user?.expected_salary_day != null ? String(user.expected_salary_day) : ''} placeholder="1–31" />
              <div>
                <label className="text-xs font-medium text-neutral-600">Country</label>
                <select name="country" defaultValue={user?.country ?? 'NG'}
                  className="mt-1 w-full border border-neutral-200 rounded-lg px-3 py-2.5">
                  <option value="NG">Nigeria</option>
                  <option value="GH">Ghana</option>
                  <option value="KE">Kenya</option>
                  <option value="US">United States</option>
                  <option value="GB">United Kingdom</option>
                </select>
              </div>
            </div>
            <div className="text-right">
              <button className="bg-blue-600 text-white text-sm font-medium rounded-lg px-5 py-2">
                Save changes
              </button>
            </div>
          </form>

          {/* notifications */}
          <div className="bg-white border border-neutral-200 rounded-xl p-5">
            <h2 className="text-sm font-semibold">Notifications</h2>
            <div className="mt-3 space-y-2 text-sm">
              {[
                ['Push Notifications', true],
                ['SMS Alerts', false],
                ['Email Notifications', true],
              ].map(([label, on]) => (
                <label key={label as string} className="flex justify-between items-center py-1.5">
                  <span className="text-neutral-600">{label}</span>
                  <input type="checkbox" defaultChecked={on as boolean} className="w-9 h-5 accent-blue-600" />
                </label>
              ))}
              <p className="text-[11px] text-neutral-400 pt-1">
                Split summaries, transfer alerts and verification results are always sent for security.
              </p>
            </div>
          </div>

          {/* security */}
          <div className="bg-white border border-neutral-200 rounded-xl p-5">
            <h2 className="text-sm font-semibold">Security</h2>
            <div className="mt-3 flex justify-between items-center text-sm">
              <div>
                <div className="text-neutral-600">Password</div>
                <div className="text-xs text-neutral-400">Last updated {new Date().toLocaleDateString('en-GB')}</div>
              </div>
              <button
                className="border border-blue-600 text-blue-600 text-xs rounded-lg px-4 py-2"
                onClick={() => alert('Password reset flow: check your email for a reset link.')}
              >
                Change password
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

function Field({
  label, name, defaultValue, type = 'text', disabled, placeholder,
}: {
  label: string
  name: string
  defaultValue?: string
  type?: string
  disabled?: boolean
  placeholder?: string
}) {
  return (
    <div>
      <label className="text-xs font-medium text-neutral-600">{label}</label>
      <input
        name={name}
        type={type}
        defaultValue={defaultValue}
        disabled={disabled}
        placeholder={placeholder}
        className="mt-1 w-full border border-neutral-200 rounded-lg px-3 py-2.5 disabled:bg-neutral-50 disabled:text-neutral-400"
      />
    </div>
  )
}
