import { useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { useAuth } from '../auth/AuthContext'
import { apiGet, apiPost, ApiError } from '../lib/api'
import { formatDate, formatDateTime, greeting, longDate, naira, txDirectionColor } from '../lib/format'

interface DashboardData {
  salary_account: {
    balance_minor: number
    account_number: string | null
    bank_name: string | null
    status: string
  }
  split_allocation_minor: number
  rule_count: number
  wallets: {
    total_minor: number
    count: number
    items: { id: string; name: string; category: string; balance_minor: number; target_amount_minor: number | null; accent_color: string }[]
  }
  fund_status: string
  partition: { wallets_minor: number; beneficiaries_minor: number; remaining_minor: number }
  recent_activity: {
    reference: string
    type: string
    status: string
    amount_minor: number
    description: string | null
    category: string | null
    created_at: string
  }[]
  setup: { progress_percent: number; steps: Record<string, boolean> }
  kyc_status: string
}

interface Txn {
  reference: string
  type: string
  status: string
  amount_minor: number
  description: string | null
  category: string | null
  destination_name: string | null
  created_at: string
}

export default function Dashboard() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [showCreateWallet, setShowCreateWallet] = useState(false)
  const [activityTab, setActivityTab] = useState<'all' | 'wallet' | 'beneficiary'>('all')

  const { data: dash } = useQuery({
    queryKey: ['dashboard'],
    queryFn: () => apiGet<DashboardData>('/dashboard'),
  })
  const { data: next } = useQuery({
    queryKey: ['splits-next'],
    queryFn: () => apiGet<{ next_salary_date: string | null }>('/splits/next'),
  })
  const { data: txns } = useQuery({
    queryKey: ['transactions', 'recent'],
    queryFn: () => apiGet<{ transactions: Txn[] }>('/transactions?page_size=8'),
  })

  const activity = useMemo(() => {
    const rows = txns?.transactions ?? []
    if (activityTab === 'all') return rows
    return rows.filter((t) =>
      activityTab === 'wallet'
        ? t.type === 'wallet_allocation' || t.type === 'wallet_to_salary'
        : t.type === 'beneficiary_transfer' || t.type === 'salary_received',
    )
  }, [txns, activityTab])

  const needsKyc = dash && dash.kyc_status !== 'approved'
  const pct = dash?.setup.progress_percent ?? 0

  return (
    <div className="space-y-6">
      {/* greeting band */}
      <div className="bg-neutral-950 text-white rounded-2xl px-6 py-5 flex flex-wrap items-center justify-between gap-4 relative">
        <div>
          <h1 className="text-xl font-semibold">
            {greeting()}, {user?.first_name}!
          </h1>
          <p className="text-xs text-white/50 mt-0.5">{longDate()}</p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={() => navigate('/transactions')}
            className="text-sm border border-white/20 rounded-lg px-4 py-2 hover:bg-white/5"
          >
            Export
          </button>
          <button
            onClick={() => setShowCreateWallet(true)}
            className="text-sm bg-blue-600 hover:bg-blue-500 rounded-lg px-4 py-2 font-medium"
          >
            + Create Wallet
          </button>
        </div>
        <div className="hidden lg:block absolute right-48 top-4 w-72 bg-white text-neutral-900 rounded-xl p-3 shadow-xl text-xs">
          <div className="flex justify-between font-medium">
            <span>Notification</span>
            <Link to="/split-rules" className="text-blue-600">View ›</Link>
          </div>
          <p className="mt-1 text-neutral-500">
            {needsKyc
              ? 'Complete onboarding to unlock splitting and get a dedicated account number.'
              : dash?.fund_status === 'funded'
                ? 'Your salary account is funded — split rules run automatically.'
                : 'Set your expected salary date so we know when to expect funds.'}
          </p>
        </div>
      </div>

      {/* onboarding banner */}
      {needsKyc && (
        <div className="bg-blue-50 border border-blue-100 rounded-xl px-5 py-4 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <span className="w-9 h-9 rounded-full bg-blue-600 text-white grid place-items-center text-sm">i</span>
            <div>
              <div className="text-sm font-medium">Complete Onboarding</div>
              <div className="text-xs text-neutral-500">
                Verify your account to unlock splitting and get a dedicated account number
              </div>
            </div>
          </div>
          <Link
            to="/kyc"
            className="bg-blue-600 text-white text-sm font-medium rounded-lg px-4 py-2 whitespace-nowrap"
          >
            Complete Onboarding →
          </Link>
        </div>
      )}

      {/* stat cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          label="Salary Account Balance"
          value={naira(dash?.salary_account.balance_minor ?? 0)}
          sub={
            dash?.salary_account.account_number ? (
              <span className="flex items-center gap-2">
                ****{dash.salary_account.account_number.slice(-4)}
                <Link to="/settings" className="text-blue-600">View Account Details</Link>
              </span>
            ) : (
              'Account not provisioned'
            )
          }
          eye
        />
        <StatCard
          label="Split Allocation"
          value={naira(dash?.split_allocation_minor ?? 0)}
          sub={`${dash?.rule_count ?? 0} rules running`}
          badge={dash?.rule_count ? `+${dash.rule_count} active` : 'No rules'}
        />
        <StatCard
          label="Total in Wallets"
          value={naira(dash?.wallets.total_minor ?? 0)}
          sub={`${dash?.wallets.count ?? 0} active wallets`}
          badge="+ Target wallets"
        />
        <StatCard
          label="Expected Next Split Run"
          value={next?.next_salary_date ? formatDate(next.next_salary_date) : '—'}
          sub="Fund Status"
          statusPill={dash?.fund_status === 'funded' ? 'Funded' : 'Unfunded'}
        />
      </div>

      {/* setup progress (empty state, matches Figma ring) */}
      {dash && pct < 100 && (
        <div className="bg-white border border-neutral-200 rounded-xl px-5 py-4 flex items-center gap-6">
          <ProgressRing percent={pct} />
          <div className="flex-1 grid sm:grid-cols-3 gap-3 text-sm">
            <SetupStep done label="Signup Account" sub="Create your PaySplit account" />
            <SetupStep
              done={dash.setup.steps.kyc}
              label="Complete KYC"
              sub="Verify using a government-issued ID"
              action={!dash.setup.steps.kyc ? () => navigate('/kyc') : undefined}
            />
            <SetupStep
              done={dash.setup.steps.first_rule}
              label="Setup Checklist"
              sub="Add salary source and set your first rule"
              action={!dash.setup.steps.first_rule ? () => navigate('/split-rules') : undefined}
            />
          </div>
        </div>
      )}

      <div className="grid lg:grid-cols-3 gap-4">
        {/* partition donut */}
        <div className="lg:col-span-1 bg-white border border-neutral-200 rounded-xl p-5">
          <div className="flex justify-between items-center">
            <h2 className="text-sm font-semibold">Salary Partition</h2>
            <Link to="/split-rules" className="text-xs text-blue-600">See rules ›</Link>
          </div>
          <div className="mt-4 flex flex-col items-center">
            <Donut
              wallets={dash?.partition.wallets_minor ?? 0}
              beneficiaries={dash?.partition.beneficiaries_minor ?? 0}
              remaining={dash?.partition.remaining_minor ?? 0}
            />
            <div className="mt-4 grid grid-cols-2 gap-4 w-full text-sm">
              <div className="border-l-2 border-blue-500 pl-2">
                <div className="text-xs text-neutral-500">Wallets</div>
                <div className="font-semibold">{naira(dash?.partition.wallets_minor ?? 0)}</div>
              </div>
              <div className="border-l-2 border-emerald-500 pl-2">
                <div className="text-xs text-neutral-500">Beneficiaries</div>
                <div className="font-semibold">{naira(dash?.partition.beneficiaries_minor ?? 0)}</div>
              </div>
            </div>
          </div>
        </div>

        {/* recent activity */}
        <div className="lg:col-span-2 bg-white border border-neutral-200 rounded-xl p-5">
          <div className="flex flex-wrap justify-between items-center gap-3">
            <h2 className="text-sm font-semibold">Recent Activity & Splits</h2>
            <div className="flex gap-1 text-xs bg-neutral-100 rounded-lg p-1">
              {(['all', 'wallet', 'beneficiary'] as const).map((t) => (
                <button
                  key={t}
                  onClick={() => setActivityTab(t)}
                  className={`px-3 py-1.5 rounded-md capitalize ${
                    activityTab === t ? 'bg-white shadow-sm font-medium' : 'text-neutral-500'
                  }`}
                >
                  {t === 'all' ? 'All Transactions' : `${t}s`}
                </button>
              ))}
            </div>
          </div>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs text-neutral-400 border-b border-neutral-100">
                  <th className="py-2">Destination / Rule</th>
                  <th>Category</th>
                  <th>Date</th>
                  <th>Status</th>
                  <th className="text-right">Amount</th>
                </tr>
              </thead>
              <tbody>
                {activity.length === 0 && (
                  <tr>
                    <td colSpan={5} className="py-10 text-center text-neutral-400 text-xs">
                      No activity yet — activity will be displayed here.
                    </td>
                  </tr>
                )}
                {activity.map((t) => (
                  <tr key={t.reference} className="border-b border-neutral-50 hover:bg-neutral-50">
                    <td className="py-2.5 font-medium">{t.description}</td>
                    <td className="text-neutral-500">{t.category}</td>
                    <td className="text-neutral-500 text-xs">{formatDateTime(t.created_at)}</td>
                    <td>
                      <StatusBadge status={t.status} />
                    </td>
                    <td className={`text-right font-medium ${txDirectionColor(t.type, t.amount_minor)}`}>
                      {t.type === 'beneficiary_transfer' || t.type === 'wallet_allocation' || t.type === 'wallet_to_salary'
                        ? '−'
                        : '+'}
                      {naira(t.amount_minor)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="mt-3 text-right">
            <Link to="/transactions" className="text-xs text-blue-600">View Full Ledger ›</Link>
          </div>
        </div>
      </div>

      {/* wallets rail */}
      <div className="bg-white border border-neutral-200 rounded-xl p-5">
        <div className="flex justify-between items-center">
          <h2 className="text-sm font-semibold">Wallets</h2>
          <Link to="/destination" className="text-xs text-blue-600">View all ›</Link>
        </div>
        <div className="mt-3 grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {(dash?.wallets.items ?? []).map((w) => (
            <Link
              key={w.id}
              to={`/destination/wallet/${w.id}`}
              className="border border-neutral-200 rounded-xl p-4 hover:border-blue-300 transition"
            >
              <div className="flex items-center gap-2">
                <span className="w-8 h-8 rounded-lg" style={{ background: w.accent_color }} />
                <div>
                  <div className="text-sm font-medium">{w.name}</div>
                  <div className="text-xs text-neutral-400 capitalize">{w.category}</div>
                </div>
              </div>
              <div className="mt-3 text-lg font-semibold">{naira(w.balance_minor)}</div>
              {w.target_amount_minor && (
                <div className="mt-2">
                  <div className="h-1.5 bg-neutral-100 rounded-full overflow-hidden">
                    <div
                      className="h-full rounded-full"
                      style={{
                        width: `${Math.min(100, (w.balance_minor / w.target_amount_minor) * 100)}%`,
                        background: w.accent_color,
                      }}
                    />
                  </div>
                  <div className="text-[10px] text-neutral-400 mt-1">
                    Target: {naira(w.target_amount_minor)}
                  </div>
                </div>
              )}
            </Link>
          ))}
          {(dash?.wallets.items ?? []).length === 0 && (
            <div className="sm:col-span-2 lg:col-span-3 text-center py-8 text-sm text-neutral-400">
              No wallet yet — you have no wallet to display yet.{' '}
              <button className="text-blue-600" onClick={() => setShowCreateWallet(true)}>
                Create a wallet
              </button>
            </div>
          )}
        </div>
      </div>

      {showCreateWallet && (
        <CreateWalletModal
          onClose={() => setShowCreateWallet(false)}
          onCreated={(id) => navigate(`/destination/wallet/${id}`)}
        />
      )}
    </div>
  )
}

/* ---------- pieces ---------- */

function StatCard({
  label, value, sub, badge, statusPill, eye,
}: {
  label: string
  value: string
  sub?: React.ReactNode
  badge?: string
  statusPill?: string
  eye?: boolean
}) {
  const [hidden, setHidden] = useState(false)
  return (
    <div className="bg-white border border-neutral-200 rounded-xl p-4">
      <div className="flex justify-between items-center">
        <span className="text-xs text-neutral-500">{label}</span>
        <span className="text-neutral-300">›</span>
      </div>
      <div className="mt-2 flex items-center gap-2">
        <span className="text-xl font-semibold">{eye && hidden ? '₦ ****' : value}</span>
        {eye && (
          <button onClick={() => setHidden((h) => !h)} className="text-neutral-300 hover:text-neutral-500" aria-label="Toggle balance">
            👁
          </button>
        )}
        {badge && (
          <span className="text-[10px] bg-emerald-50 text-emerald-600 px-1.5 py-0.5 rounded">{badge}</span>
        )}
        {statusPill && (
          <span
            className={`text-[10px] px-1.5 py-0.5 rounded ${
              statusPill === 'Funded' ? 'bg-emerald-50 text-emerald-600' : 'bg-red-50 text-red-600'
            }`}
          >
            {statusPill}
          </span>
        )}
      </div>
      {sub && <div className="text-[11px] text-neutral-400 mt-1">{sub}</div>}
    </div>
  )
}

export function StatusBadge({ status }: { status: string }) {
  const styles: Record<string, string> = {
    success: 'bg-emerald-50 text-emerald-600',
    pending: 'bg-amber-50 text-amber-600',
    retrying: 'bg-amber-50 text-amber-600',
    failed: 'bg-red-50 text-red-600',
    reversed: 'bg-neutral-100 text-neutral-600',
  }
  return (
    <span className={`text-[10px] px-2 py-0.5 rounded-full capitalize ${styles[status] ?? 'bg-neutral-100'}`}>
      {status}
    </span>
  )
}

function ProgressRing({ percent }: { percent: number }) {
  const r = 26
  const c = 2 * Math.PI * r
  return (
    <div className="relative w-16 h-16 shrink-0">
      <svg viewBox="0 0 64 64" className="w-full h-full -rotate-90">
        <circle cx="32" cy="32" r={r} fill="none" stroke="#E5E7EB" strokeWidth="6" />
        <circle
          cx="32" cy="32" r={r} fill="none" stroke="#2563EB" strokeWidth="6"
          strokeDasharray={c} strokeDashoffset={c * (1 - percent / 100)} strokeLinecap="round"
        />
      </svg>
      <span className="absolute inset-0 grid place-items-center text-xs font-semibold">{percent}%</span>
    </div>
  )
}

function SetupStep({
  done, label, sub, action,
}: { done: boolean; label: string; sub: string; action?: () => void }) {
  return (
    <div className="border border-neutral-100 rounded-lg px-3 py-2 flex justify-between items-center gap-2">
      <div>
        <div className="text-xs font-medium">{label}</div>
        <div className="text-[10px] text-neutral-400">{sub}</div>
      </div>
      {done ? (
        <span className="text-emerald-600 text-xs">✓ Done</span>
      ) : (
        <button onClick={action} className="text-[10px] bg-blue-600 text-white px-2 py-1 rounded">
          Start
        </button>
      )}
    </div>
  )
}

function Donut({
  wallets, beneficiaries, remaining,
}: { wallets: number; beneficiaries: number; remaining: number }) {
  const total = wallets + beneficiaries + remaining || 1
  const segments = [
    { value: wallets, color: '#2563EB' },
    { value: beneficiaries, color: '#10B981' },
    { value: remaining, color: '#E5E7EB' },
  ]
  let offset = 0
  return (
    <div className="relative w-40 h-40">
      <svg viewBox="0 0 42 42" className="w-full h-full -rotate-90">
        {segments.map((s, i) => {
          const frac = (s.value / total) * 100
          const el = (
            <circle
              key={i} cx="21" cy="21" r="15.9" fill="none"
              stroke={s.color} strokeWidth="5"
              strokeDasharray={`${frac} ${100 - frac}`}
              strokeDashoffset={-offset}
            />
          )
          offset += frac
          return el
        })}
      </svg>
      <div className="absolute inset-0 grid place-items-center text-center">
        <div>
          <div className="text-[10px] text-neutral-400">Salary Remaining</div>
          <div className="text-sm font-semibold">{naira(remaining)}</div>
        </div>
      </div>
    </div>
  )
}

function CreateWalletModal({
  onClose, onCreated,
}: { onClose: () => void; onCreated: (id: string) => void }) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  return (
    <div className="fixed inset-0 bg-black/50 grid place-items-center p-4 z-50" onClick={onClose}>
      <div className="bg-white rounded-2xl w-full max-w-md p-6" onClick={(e) => e.stopPropagation()}>
        <div className="flex justify-between items-center">
          <h3 className="font-semibold">Create New Wallet</h3>
          <button onClick={onClose} className="text-neutral-400">✕</button>
        </div>
        {error && <div className="mt-3 text-sm text-red-600 bg-red-50 rounded-lg px-3 py-2">{error}</div>}
        <form
          className="mt-4 space-y-3 text-sm"
          onSubmit={async (e) => {
            e.preventDefault()
            setBusy(true)
            setError('')
            const fd = new FormData(e.currentTarget)
            try {
              const w = await apiPost<{ id: string }>('/wallets', {
                name: fd.get('name'),
                category: fd.get('category'),
                target_amount_minor: fd.get('target')
                  ? Math.round(Number(fd.get('target')) * 100)
                  : null,
                accent_color: fd.get('color') || '#22C55E',
              })
              onCreated(w.id)
            } catch (err) {
              setError(err instanceof ApiError ? err.message : 'Failed')
            } finally {
              setBusy(false)
            }
          }}
        >
          <div>
            <label className="text-xs font-medium text-neutral-600">Wallet Name *</label>
            <input name="name" required placeholder="e.g. Children school fees"
              className="mt-1 w-full border border-neutral-200 rounded-lg px-3 py-2.5" />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs font-medium text-neutral-600">Select Category</label>
              <select name="category" className="mt-1 w-full border border-neutral-200 rounded-lg px-3 py-2.5">
                {['savings', 'emergency', 'rent', 'bills', 'education', 'travel', 'investment', 'other'].map((c) => (
                  <option key={c} value={c} className="capitalize">{c}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-xs font-medium text-neutral-600">Accent Color</label>
              <select name="color" className="mt-1 w-full border border-neutral-200 rounded-lg px-3 py-2.5">
                <option value="#22C55E">Green</option>
                <option value="#EF4444">Red</option>
                <option value="#8B5CF6">Purple</option>
                <option value="#2563EB">Blue</option>
                <option value="#F59E0B">Amber</option>
              </select>
            </div>
          </div>
          <div>
            <label className="text-xs font-medium text-neutral-600">Budget Target Amount (₦) — optional</label>
            <input name="target" type="number" min="1" placeholder="e.g. 1500000"
              className="mt-1 w-full border border-neutral-200 rounded-lg px-3 py-2.5" />
          </div>
          <div className="flex gap-3 pt-2">
            <button type="button" onClick={onClose}
              className="flex-1 border border-neutral-200 rounded-lg py-2.5">
              Cancel
            </button>
            <button disabled={busy}
              className="flex-1 bg-blue-600 text-white rounded-lg py-2.5 font-medium disabled:opacity-60">
              {busy ? 'Creating…' : 'Create Wallet'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
