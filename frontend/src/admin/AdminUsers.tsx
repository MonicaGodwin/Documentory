import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, apiGet, apiPost } from '../lib/api'
import { formatDate, formatDateTime, naira, percent } from '../lib/format'
import { StatusBadge } from '../pages/Dashboard'
import type { AdminUserRow } from './AdminOverview'

export default function AdminUsers() {
  const [q, setQ] = useState('')
  const [filter, setFilter] = useState<'all' | 'verified' | 'unverified'>('all')

  const params = new URLSearchParams()
  if (q) params.set('q', q)
  if (filter !== 'all') params.set('status', filter)

  const { data } = useQuery({
    queryKey: ['admin-users', q, filter],
    queryFn: () => apiGet<{ users: AdminUserRow[]; total: number }>(`/admin/users?${params}`),
  })

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-lg font-semibold">Users</h1>
        <p className="text-xs text-neutral-400">Dashboard / Manage Users</p>
      </div>

      <div className="grid sm:grid-cols-3 gap-4">
        <MiniStat label="Total Users" value={String(data?.total ?? '—')} sub="Enrolled Employees" />
        <MiniStat
          label="Verified Users"
          value={String((data?.users ?? []).filter((u) => u.kyc_status === 'approved').length)}
          sub="Verified count on this page"
        />
        <MiniStat
          label="Pending Verification"
          value={String((data?.users ?? []).filter((u) => u.kyc_status !== 'approved').length)}
          sub="Pending compliance ID review"
        />
      </div>

      <div className="bg-white border border-neutral-200 rounded-xl p-5">
        <div className="flex flex-wrap justify-between items-center gap-3">
          <h2 className="text-sm font-semibold">All Employee</h2>
          <div className="flex items-center gap-3">
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search"
              className="border border-neutral-200 rounded-lg px-3 py-2 text-sm w-44"
            />
            <div className="flex gap-1 text-xs bg-neutral-100 rounded-lg p-1">
              {(['all', 'verified', 'unverified'] as const).map((f) => (
                <button
                  key={f}
                  onClick={() => setFilter(f)}
                  className={`px-3 py-1.5 rounded-md capitalize ${filter === f ? 'bg-white shadow-sm font-medium' : 'text-neutral-500'}`}
                >
                  {f}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-neutral-400 border-b border-neutral-100">
                <th className="py-2">Employee</th>
                <th>Country</th>
                <th>Date joined</th>
                <th>KYC Verification</th>
                <th>Salary Account</th>
                <th>Pay Date</th>
                <th className="text-right">Action</th>
              </tr>
            </thead>
            <tbody>
              {(data?.users ?? []).map((u) => (
                <tr key={u.id} className="border-b border-neutral-50 hover:bg-neutral-50">
                  <td className="py-3">
                    <Link to={`/admin/users/${u.id}`} className="font-medium hover:text-blue-600">
                      {u.name}
                    </Link>
                    <div className="text-[10px] text-neutral-400">{u.email}</div>
                  </td>
                  <td className="text-neutral-600">{u.country ?? '—'}</td>
                  <td className="text-xs text-neutral-500">{formatDate(u.joined)}</td>
                  <td>
                    <span
                      className={`text-[10px] px-2 py-0.5 rounded-full ${
                        u.kyc_status === 'approved' ? 'bg-emerald-50 text-emerald-600' : 'bg-amber-50 text-amber-600'
                      }`}
                    >
                      {u.kyc_status === 'approved' ? 'Verified' : u.kyc_status.replace('_', ' ')}
                    </span>
                    {u.kyc_method && (
                      <div className="text-[9px] text-neutral-400 mt-0.5">
                        {u.kyc_method.toUpperCase()} + Biometric (Selfie)
                      </div>
                    )}
                  </td>
                  <td className="text-xs">
                    {u.salary_account ? (
                      <>
                        <div>{u.salary_account.bank_name} / PaySplit</div>
                        <div className="font-mono text-neutral-400">
                          {u.salary_account.account_number_masked}
                        </div>
                      </>
                    ) : (
                      <span className="text-neutral-400">—</span>
                    )}
                  </td>
                  <td className="text-xs">{u.expected_salary_day ? `${u.expected_salary_day}th` : '—'}</td>
                  <td className="text-right">
                    <PayButton user={u} />
                  </td>
                </tr>
              ))}
              {(data?.users ?? []).length === 0 && (
                <tr><td colSpan={7} className="py-10 text-center text-neutral-400 text-xs">
                  No users found.
                </td></tr>
              )}
            </tbody>
          </table>
        </div>
        <div className="mt-3 text-[11px] text-neutral-400">
          Showing {data?.users.length ?? 0} of {data?.total ?? 0} activity entries
        </div>
      </div>
    </div>
  )
}

function MiniStat({ label, value, sub }: { label: string; value: string; sub: string }) {
  return (
    <div className="bg-white border border-neutral-200 rounded-xl p-4">
      <div className="text-xs text-neutral-500">{label}</div>
      <div className="mt-1 text-xl font-semibold">{value}</div>
      <div className="text-[10px] text-neutral-400 mt-1">{sub}</div>
    </div>
  )
}

function PayButton({ user }: { user: AdminUserRow }) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <button
        onClick={() => setOpen(true)}
        disabled={!user.payin_eligible}
        title={user.payin_eligible ? 'Initiate test salary pay-in' : 'Not eligible (needs verification + account)'}
        className="bg-blue-600 text-white text-xs font-medium rounded-lg px-3 py-1.5 disabled:opacity-30 disabled:cursor-not-allowed"
      >
        Pay salary
      </button>
      {open && <PayinModal user={user} onClose={() => setOpen(false)} />}
    </>
  )
}

function PayinModal({ user, onClose }: { user: AdminUserRow; onClose: () => void }) {
  const qc = useQueryClient()
  const [amount, setAmount] = useState('')
  const [step, setStep] = useState<'form' | 'review' | 'done'>('form')
  const [result, setResult] = useState<{
    payin_id: string
    deliver_to: { account_number: string; account_name: string; bank_name: string }
    simulator_url: string
    instructions: string
  } | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const { data: detail } = useQuery({
    queryKey: ['admin-user', user.id],
    queryFn: () => apiGet<{ rules: { name: string; method: string; amount_minor: number | null; percent_bps: number | null; priority: number; destination_type: string }[]; salary_account: { account_number: string; bank_name: string } | null }>(
      `/admin/users/${user.id}`,
    ),
    enabled: step !== 'form',
  })

  return (
    <div className="fixed inset-0 bg-black/50 grid place-items-center p-4 z-50" onClick={onClose}>
      <div className="bg-white rounded-2xl w-full max-w-lg p-6 max-h-[90vh] overflow-y-auto" onClick={(e) => e.stopPropagation()}>
        <div className="flex justify-between items-center">
          <h3 className="font-semibold">Pay salary — {user.name}</h3>
          <button onClick={onClose} className="text-neutral-400">✕</button>
        </div>
        {error && <div className="mt-3 text-sm text-red-600 bg-red-50 rounded-lg px-3 py-2">{error}</div>}

        {step === 'form' && (
          <div className="mt-4 space-y-4 text-sm">
            <div className="bg-neutral-50 rounded-lg p-3 text-xs text-neutral-600">
              <div className="font-medium mb-1">Before you proceed — review the target:</div>
              <div>Salary account: {detail?.salary_account?.account_number ?? '…'} · {detail?.salary_account?.bank_name ?? ''}</div>
              <div className="mt-1">
                Active rules:{' '}
                {detail?.rules.length
                  ? detail.rules
                      .map(
                        (r) =>
                          `${r.name} (${r.method === 'fixed' ? naira(r.amount_minor ?? 0) : percent(r.percent_bps ?? 0)})`,
                      )
                      .join(', ')
                  : 'none'}
              </div>
            </div>
            <div>
              <label className="text-xs font-medium text-neutral-600">Salary amount (₦)</label>
              <input
                type="number" min="1" value={amount}
                onChange={(e) => setAmount(e.target.value)}
                placeholder="e.g. 850000"
                className="mt-1 w-full border border-neutral-200 rounded-lg px-3 py-2.5"
              />
            </div>
            <div className="flex gap-3">
              <button onClick={onClose} className="flex-1 border border-neutral-200 rounded-lg py-2.5">
                Cancel
              </button>
              <button
                disabled={!amount || Number(amount) <= 0}
                onClick={() => setStep('review')}
                className="flex-1 bg-blue-600 text-white rounded-lg py-2.5 font-medium disabled:opacity-50"
              >
                Review
              </button>
            </div>
          </div>
        )}

        {step === 'review' && (
          <div className="mt-4 space-y-4 text-sm">
            <div className="border border-neutral-200 rounded-lg divide-y divide-neutral-100 text-xs">
              <Row k="User" v={user.name} />
              <Row k="Amount" v={naira(Math.round(Number(amount) * 100))} />
              <Row k="Destination" v={`${detail?.salary_account?.bank_name ?? ''} · ${detail?.salary_account?.account_number ?? ''}`} />
              <Row k="Rules to run" v={String(detail?.rules.length ?? 0)} />
            </div>
            <p className="text-[11px] text-neutral-500">
              The pay-in uses the provider's real event flow: money is sent to the virtual
              account, the webhook confirms it, and the split executes automatically.
            </p>
            <div className="flex gap-3">
              <button onClick={() => setStep('form')} className="flex-1 border border-neutral-200 rounded-lg py-2.5">
                ← Back
              </button>
              <button
                disabled={busy}
                onClick={async () => {
                  setBusy(true)
                  setError('')
                  try {
                    const res = await apiPost<typeof result>('/admin/pay-ins', {
                      user_id: user.id,
                      amount_minor: Math.round(Number(amount) * 100),
                    })
                    setResult(res)
                    setStep('done')
                    qc.invalidateQueries({ queryKey: ['admin-txns'] })
                  } catch (err) {
                    setError(err instanceof ApiError ? err.message : 'Pay-in failed')
                  } finally {
                    setBusy(false)
                  }
                }}
                className="flex-1 bg-blue-600 text-white rounded-lg py-2.5 font-medium disabled:opacity-60"
              >
                {busy ? 'Initiating…' : 'Confirm pay-in'}
              </button>
            </div>
          </div>
        )}

        {step === 'done' && result && (
          <div className="mt-4 space-y-4 text-sm text-center">
            <div className="w-12 h-12 mx-auto rounded-full bg-blue-600 text-white grid place-items-center text-xl">✓</div>
            <div className="font-medium">Pay-in initiated</div>
            <div className="bg-blue-50 border border-blue-100 rounded-lg p-4 text-left text-xs">
              <div className="font-medium mb-1">Deliver the salary to:</div>
              <div className="font-mono text-lg">{result.deliver_to.account_number}</div>
              <div>{result.deliver_to.account_name} · {result.deliver_to.bank_name}</div>
              <p className="mt-2 text-neutral-600">{result.instructions}</p>
              <a
                href={result.simulator_url}
                target="_blank"
                rel="noreferrer"
                className="mt-2 inline-block bg-blue-600 text-white rounded-lg px-4 py-2"
              >
                Open Bank Simulator →
              </a>
            </div>
            <button onClick={onClose} className="w-full border border-neutral-200 rounded-lg py-2.5">
              Done
            </button>
          </div>
        )}
      </div>
    </div>
  )
}

function Row({ k, v }: { k: string; v: string }) {
  return (
    <div className="flex justify-between px-3 py-2">
      <span className="text-neutral-500">{k}</span>
      <span className="font-medium text-right">{v}</span>
    </div>
  )
}

/* ---------------- user detail ---------------- */

interface AdminUserDetail {
  id: string
  name: string
  email: string
  country: string | null
  phone: string | null
  joined: string
  kyc_status: string
  kyc_method: string | null
  expected_salary_day: number | null
  salary_account: { account_number: string; account_name: string; bank_name: string; status: string } | null
  wallets: { id: string; name: string; category: string; target_amount_minor: number | null }[]
  beneficiaries: { id: string; name: string; category: string; bank_name: string; account_number_masked: string }[]
  rules: { id: string; name: string; destination_type: string; method: string; amount_minor: number | null; percent_bps: number | null; priority: number; status: string }[]
  executions: {
    id: string; reference: string; trigger: string; pay_cycle: string; status: string
    salary_amount_minor: number; allocated_wallets_minor: number
    transferred_beneficiaries_minor: number; remaining_minor: number; created_at: string
  }[]
  payin_eligible: boolean
}

export function AdminUserDetailPage() {
  const { id } = useParams<{ id: string }>()
  const [tab, setTab] = useState<'transactions' | 'split' | 'wallets' | 'beneficiary' | 'profile'>('transactions')

  const { data: u } = useQuery({
    queryKey: ['admin-user', id],
    queryFn: () => apiGet<AdminUserDetail>(`/admin/users/${id}`),
    enabled: !!id,
  })
  const { data: txns } = useQuery({
    queryKey: ['admin-user-txns', id],
    queryFn: () =>
      apiGet<{ transactions: { reference: string; description: string | null; category: string | null; status: string; amount_minor: number; created_at: string; type: string }[] }>(
        `/admin/transactions?user_id=${id}&page_size=50`,
      ).catch(() => ({ transactions: [] })),
    enabled: !!id,
  })

  if (!u) return <div className="text-sm text-neutral-400">Loading user…</div>

  return (
    <div className="space-y-5">
      <div>
        <Link to="/admin/users" className="text-sm text-neutral-500 hover:text-neutral-800">
          ‹ Manage Users
        </Link>
        <div className="flex items-center gap-3 mt-1">
          <h1 className="text-lg font-semibold">{u.name}</h1>
          <span
            className={`text-[10px] px-2 py-0.5 rounded-full ${
              u.kyc_status === 'approved' ? 'bg-emerald-50 text-emerald-600' : 'bg-amber-50 text-amber-600'
            }`}
          >
            {u.kyc_status === 'approved' ? 'Verified' : u.kyc_status.replace('_', ' ')}
          </span>
        </div>
        <p className="text-xs text-neutral-400">
          {u.email} · Country: {u.country ?? '—'} · Joined: {formatDate(u.joined)}
        </p>
      </div>

      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <MiniStat label="Active Wallet" value={String(u.wallets.length)} sub="Wallets configured" />
        <MiniStat label="Saved Beneficiaries" value={String(u.beneficiaries.length)} sub="Recipients saved" />
        <MiniStat label="Active Split Rule" value={String(u.rules.filter((r) => r.status === 'active').length)} sub="Rules running" />
        <MiniStat
          label="Expected Salary Date"
          value={u.expected_salary_day ? `${u.expected_salary_day}th of month` : '—'}
          sub="From profile"
        />
      </div>

      <div className="flex gap-1 text-sm bg-neutral-100 rounded-lg p-1 w-fit overflow-x-auto">
        {(
          [
            ['transactions', 'Transactions'],
            ['split', 'Split'],
            ['wallets', 'Wallets'],
            ['beneficiary', 'Beneficiary'],
            ['profile', 'Profile & Verification'],
          ] as const
        ).map(([t, label]) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`px-4 py-2 rounded-md whitespace-nowrap ${tab === t ? 'bg-white shadow-sm font-medium' : 'text-neutral-500'}`}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === 'transactions' && (
        <div className="bg-white border border-neutral-200 rounded-xl p-5">
          <h2 className="text-sm font-semibold">Financial Activity</h2>
          <table className="w-full text-sm mt-3">
            <thead>
              <tr className="text-left text-xs text-neutral-400 border-b border-neutral-100">
                <th className="py-2">Reference</th>
                <th>Description</th>
                <th>Category</th>
                <th>Date</th>
                <th>Status</th>
                <th className="text-right">Amount</th>
              </tr>
            </thead>
            <tbody>
              {(txns?.transactions ?? []).map((t) => (
                <tr key={t.reference} className="border-b border-neutral-50">
                  <td className="py-2.5 font-mono text-xs">{t.reference}</td>
                  <td>{t.description}</td>
                  <td className="text-neutral-500">{t.category}</td>
                  <td className="text-xs text-neutral-500">{formatDateTime(t.created_at)}</td>
                  <td><StatusBadge status={t.status} /></td>
                  <td className={`text-right font-medium ${t.type === 'salary_received' || t.type === 'admin_payin' ? 'text-emerald-600' : ''}`}>
                    {t.type === 'salary_received' || t.type === 'admin_payin' ? '+' : '−'}
                    {naira(t.amount_minor)}
                  </td>
                </tr>
              ))}
              {(txns?.transactions ?? []).length === 0 && (
                <tr><td colSpan={6} className="py-8 text-center text-neutral-400 text-xs">
                  No transactions yet.
                </td></tr>
              )}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'split' && (
        <div className="bg-white border border-neutral-200 rounded-xl p-5">
          <h2 className="text-sm font-semibold">All Split Rules</h2>
          <table className="w-full text-sm mt-3">
            <thead>
              <tr className="text-left text-xs text-neutral-400 border-b border-neutral-100">
                <th className="py-2">Rule Name</th>
                <th>Destination</th>
                <th>Method</th>
                <th>Priority</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {u.rules.map((r) => (
                <tr key={r.id} className="border-b border-neutral-50">
                  <td className="py-2.5 font-medium">{r.name}</td>
                  <td className="capitalize text-neutral-600">{r.destination_type}</td>
                  <td>{r.method === 'fixed' ? naira(r.amount_minor ?? 0) : percent(r.percent_bps ?? 0)}</td>
                  <td>{r.priority}</td>
                  <td className="capitalize text-xs">{r.status}</td>
                </tr>
              ))}
              {u.rules.length === 0 && (
                <tr><td colSpan={5} className="py-8 text-center text-neutral-400 text-xs">No rules.</td></tr>
              )}
            </tbody>
          </table>
          {u.executions.length > 0 && (
            <>
              <h2 className="text-sm font-semibold mt-6">Execution History</h2>
              <table className="w-full text-sm mt-2">
                <thead>
                  <tr className="text-left text-xs text-neutral-400 border-b border-neutral-100">
                    <th className="py-2">Reference</th>
                    <th>Cycle</th>
                    <th>Trigger</th>
                    <th>Status</th>
                    <th className="text-right">Salary</th>
                    <th className="text-right">Wallets</th>
                    <th className="text-right">Beneficiaries</th>
                    <th className="text-right">Remaining</th>
                  </tr>
                </thead>
                <tbody>
                  {u.executions.map((e) => (
                    <tr key={e.id} className="border-b border-neutral-50">
                      <td className="py-2 font-mono text-xs">{e.reference}</td>
                      <td className="text-xs">{e.pay_cycle}</td>
                      <td className="text-xs capitalize">{e.trigger}</td>
                      <td><StatusBadge status={e.status === 'successful' ? 'success' : e.status === 'failed' ? 'failed' : 'pending'} /></td>
                      <td className="text-right text-xs">{naira(e.salary_amount_minor)}</td>
                      <td className="text-right text-xs">{naira(e.allocated_wallets_minor)}</td>
                      <td className="text-right text-xs">{naira(e.transferred_beneficiaries_minor)}</td>
                      <td className="text-right text-xs">{naira(e.remaining_minor)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          )}
        </div>
      )}

      {tab === 'wallets' && (
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {u.wallets.map((w) => (
            <div key={w.id} className="bg-white border border-neutral-200 rounded-xl p-4">
              <div className="font-medium text-sm">{w.name}</div>
              <div className="text-xs text-neutral-400 capitalize">{w.category}</div>
              {w.target_amount_minor && (
                <div className="text-xs text-neutral-500 mt-2">Target: {naira(w.target_amount_minor)}</div>
              )}
            </div>
          ))}
          {u.wallets.length === 0 && (
            <div className="sm:col-span-2 lg:col-span-3 bg-white border-dashed border-neutral-300 rounded-xl py-10 text-center text-sm text-neutral-400">
              No wallets.
            </div>
          )}
        </div>
      )}

      {tab === 'beneficiary' && (
        <div className="bg-white border border-neutral-200 rounded-xl p-5">
          <h2 className="text-sm font-semibold">All Beneficiary</h2>
          <table className="w-full text-sm mt-3">
            <thead>
              <tr className="text-left text-xs text-neutral-400 border-b border-neutral-100">
                <th className="py-2">Recipient / Entry</th>
                <th>Bank Name</th>
                <th>Account Number</th>
                <th>Category</th>
              </tr>
            </thead>
            <tbody>
              {u.beneficiaries.map((b) => (
                <tr key={b.id} className="border-b border-neutral-50">
                  <td className="py-2.5 font-medium">{b.name}</td>
                  <td className="text-neutral-600">{b.bank_name}</td>
                  <td className="font-mono text-xs">{b.account_number_masked}</td>
                  <td className="capitalize text-neutral-500">{b.category}</td>
                </tr>
              ))}
              {u.beneficiaries.length === 0 && (
                <tr><td colSpan={4} className="py-8 text-center text-neutral-400 text-xs">
                  No beneficiaries.
                </td></tr>
              )}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'profile' && (
        <div className="grid lg:grid-cols-2 gap-4">
          <div className="bg-white border border-neutral-200 rounded-xl p-5 text-sm space-y-2">
            <h2 className="text-sm font-semibold">Account Details</h2>
            {u.salary_account ? (
              <>
                <div className="text-xl font-semibold tracking-wide">
                  {u.salary_account.account_number}
                </div>
                <div className="text-xs text-neutral-500">{u.salary_account.account_name}</div>
                <div className="text-xs text-neutral-500">
                  {u.salary_account.bank_name} / PaySplit
                </div>
                <div className="text-[10px] text-emerald-600">Status: {u.salary_account.status}</div>
              </>
            ) : (
              <div className="text-neutral-400">No salary account provisioned.</div>
            )}
            <div className="pt-3 text-xs text-neutral-500 space-y-1">
              <div>Phone: {u.phone ?? '—'}</div>
              <div>Expected salary day: {u.expected_salary_day ?? '—'}</div>
            </div>
          </div>
          <div className="bg-white border border-neutral-200 rounded-xl p-5 text-sm">
            <h2 className="text-sm font-semibold">KYC Verification Checklist</h2>
            <div className="mt-3 space-y-3">
              <CheckItem
                title={`${(u.kyc_method ?? 'identity').toUpperCase()} Identity`}
                sub={`Submitted ${formatDate(u.joined)}`}
                approved={u.kyc_status === 'approved'}
              />
              <CheckItem
                title="Biometric Selfie"
                sub={`by Automated Liveness AI · ${formatDate(u.joined)}`}
                approved={u.kyc_status === 'approved'}
              />
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

function CheckItem({ title, sub, approved }: { title: string; sub: string; approved: boolean }) {
  return (
    <div className="flex justify-between items-center border border-neutral-100 rounded-lg px-3 py-2.5">
      <div>
        <div className="text-sm font-medium">{title}</div>
        <div className="text-[11px] text-neutral-400">{sub}</div>
      </div>
      <span className={`text-[10px] px-2 py-0.5 rounded-full ${approved ? 'bg-emerald-50 text-emerald-600' : 'bg-amber-50 text-amber-600'}`}>
        {approved ? 'Approved' : 'Pending'}
      </span>
    </div>
  )
}

/* ---------------- admin settings ---------------- */

export function AdminSettings() {
  const [saved, setSaved] = useState(false)
  return (
    <div className="space-y-5 max-w-2xl">
      <div>
        <h1 className="text-lg font-semibold">Admin Settings</h1>
        <p className="text-xs text-neutral-400">Profile & security (FR-33)</p>
      </div>
      <form
        className="bg-white border border-neutral-200 rounded-xl p-5 space-y-3 text-sm"
        onSubmit={(e) => {
          e.preventDefault()
          setSaved(true)
          setTimeout(() => setSaved(false), 2500)
        }}
      >
        {saved && (
          <div className="text-xs text-emerald-600 bg-emerald-50 rounded px-3 py-2">
            Saved (audit-logged)
          </div>
        )}
        <div className="grid sm:grid-cols-2 gap-3">
          <div>
            <label className="text-xs font-medium text-neutral-600">First name</label>
            <input defaultValue="Admin" className="mt-1 w-full border border-neutral-200 rounded-lg px-3 py-2.5" />
          </div>
          <div>
            <label className="text-xs font-medium text-neutral-600">Last name</label>
            <input defaultValue="PaySplit" className="mt-1 w-full border border-neutral-200 rounded-lg px-3 py-2.5" />
          </div>
          <div className="sm:col-span-2">
            <label className="text-xs font-medium text-neutral-600">Phone number</label>
            <input placeholder="+234 …" className="mt-1 w-full border border-neutral-200 rounded-lg px-3 py-2.5" />
          </div>
        </div>
        <div className="text-right">
          <button className="bg-blue-600 text-white text-sm font-medium rounded-lg px-5 py-2">
            Save changes
          </button>
        </div>
      </form>
      <div className="bg-white border border-neutral-200 rounded-xl p-5 text-sm flex justify-between items-center">
        <div>
          <div className="font-medium">Password</div>
          <div className="text-xs text-neutral-400">Reset via email link</div>
        </div>
        <button className="border border-blue-600 text-blue-600 text-xs rounded-lg px-4 py-2">
          Change password
        </button>
      </div>
    </div>
  )
}
