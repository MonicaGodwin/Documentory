import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, apiGet, apiPost } from '../lib/api'
import { formatDate, naira } from '../lib/format'
import { StatusBadge } from './Dashboard'

interface Wallet {
  id: string
  name: string
  category: string
  balance_minor: number
  target_amount_minor: number | null
  target_progress: number | null
  accent_color: string
  created_at: string
  linked_rule: { id: string } | null
}

interface Beneficiary {
  id: string
  name: string
  category: string
  bank_name: string
  account_number_masked: string
  account_name: string | null
  created_at: string
  linked_rule: { id: string } | null
}

export default function Destinations() {
  const [tab, setTab] = useState<'wallets' | 'beneficiary'>('wallets')
  const [modal, setModal] = useState<null | 'wallet' | 'beneficiary'>(null)

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap justify-between items-center gap-3">
        <div>
          <h1 className="text-lg font-semibold">Destinations</h1>
          <p className="text-xs text-neutral-400">Dashboard / Destinations</p>
        </div>
        <button
          onClick={() => setModal(tab === 'wallets' ? 'wallet' : 'beneficiary')}
          className="bg-blue-600 text-white text-sm font-medium rounded-lg px-4 py-2.5"
        >
          + {tab === 'wallets' ? 'Create Wallet' : 'Add Beneficiary'}
        </button>
      </div>

      <div className="flex gap-1 text-sm bg-neutral-100 rounded-lg p-1 w-fit">
        {(
          [
            ['wallets', 'Wallets'],
            ['beneficiary', 'Beneficiary'],
          ] as const
        ).map(([t, label]) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`px-4 py-2 rounded-md ${
              tab === t ? 'bg-white shadow-sm font-medium' : 'text-neutral-500'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === 'wallets' ? <WalletsTab /> : <BeneficiariesTab />}

      {modal === 'wallet' && <WalletModal onClose={() => setModal(null)} />}
      {modal === 'beneficiary' && <BeneficiaryModal onClose={() => setModal(null)} />}
    </div>
  )
}

function WalletsTab() {
  const { data } = useQuery({
    queryKey: ['wallets'],
    queryFn: () => apiGet<{ wallets: Wallet[] }>('/wallets'),
  })
  const wallets = data?.wallets ?? []

  return (
    <div className="space-y-5">
      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {wallets.map((w) => (
          <Link
            key={w.id}
            to={`/destination/wallet/${w.id}`}
            className="bg-white border border-neutral-200 rounded-xl p-5 hover:border-blue-300 transition"
          >
            <div className="flex items-center gap-3">
              <span className="w-10 h-10 rounded-xl" style={{ background: w.accent_color }} />
              <div>
                <div className="font-medium text-sm">{w.name}</div>
                <div className="text-xs text-neutral-400 capitalize">{w.category}</div>
              </div>
              <div className="ml-auto font-semibold">{naira(w.balance_minor)}</div>
            </div>
            {w.target_amount_minor ? (
              <div className="mt-4">
                <div className="flex justify-between text-[11px] text-neutral-500">
                  <span>Target: {naira(w.target_amount_minor)}</span>
                  <span>{Math.round((w.target_progress ?? 0) * 100)}%</span>
                </div>
                <div className="mt-1 h-2 bg-neutral-100 rounded-full overflow-hidden">
                  <div
                    className="h-full rounded-full"
                    style={{
                      width: `${Math.min(100, (w.target_progress ?? 0) * 100)}%`,
                      background: w.accent_color,
                    }}
                  />
                </div>
              </div>
            ) : (
              <div className="mt-4 text-[11px] text-neutral-400">No target set</div>
            )}
            <div className="mt-3 flex justify-between text-[11px] text-neutral-400">
              <span>Created: {formatDate(w.created_at)}</span>
              <span className="text-blue-600">View wallet →</span>
            </div>
          </Link>
        ))}
        {wallets.length === 0 && (
          <div className="sm:col-span-2 lg:col-span-3 bg-white border border-dashed border-neutral-300 rounded-xl py-12 text-center text-sm text-neutral-400">
            No wallet yet — create a wallet to start saving part of your salary.
          </div>
        )}
      </div>

      <WalletActivity />
    </div>
  )
}

function WalletActivity() {
  const { data } = useQuery({
    queryKey: ['transactions', 'wallet-activity'],
    queryFn: () => apiGet<{ transactions: unknown[] }>('/transactions?page_size=8&destination=wallet'),
  })
  const rows = (data?.transactions ?? []) as {
    reference: string
    description: string | null
    category: string | null
    status: string
    amount_minor: number
    type: string
    created_at: string
  }[]

  return (
    <div className="bg-white border border-neutral-200 rounded-xl p-5">
      <h2 className="text-sm font-semibold">All Wallet Activity</h2>
      <table className="w-full text-sm mt-3">
        <thead>
          <tr className="text-left text-xs text-neutral-400 border-b border-neutral-100">
            <th className="py-2">Reference</th>
            <th>Destination</th>
            <th>Category</th>
            <th>Date</th>
            <th>Status</th>
            <th className="text-right">Amount</th>
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 && (
            <tr><td colSpan={6} className="py-8 text-center text-neutral-400 text-xs">No wallet activity yet.</td></tr>
          )}
          {rows.map((t) => (
            <tr key={t.reference} className="border-b border-neutral-50">
              <td className="py-2.5 font-mono text-xs">{t.reference}</td>
              <td>{t.description}</td>
              <td className="text-neutral-500">{t.category}</td>
              <td className="text-xs text-neutral-500">{formatDate(t.created_at)}</td>
              <td><StatusBadge status={t.status} /></td>
              <td className={`text-right font-medium ${t.type === 'wallet_to_salary' ? 'text-red-600' : 'text-emerald-600'}`}>
                {t.type === 'wallet_to_salary' ? '−' : '+'}{naira(t.amount_minor)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function BeneficiariesTab() {
  const { data } = useQuery({
    queryKey: ['beneficiaries'],
    queryFn: () => apiGet<{ beneficiaries: Beneficiary[] }>('/beneficiaries'),
  })
  const rows = data?.beneficiaries ?? []

  return (
    <div className="bg-white border border-neutral-200 rounded-xl p-5">
      <h2 className="text-sm font-semibold">All Beneficiary</h2>
      <table className="w-full text-sm mt-3">
        <thead>
          <tr className="text-left text-xs text-neutral-400 border-b border-neutral-100">
            <th className="py-2">Recipient / Entry</th>
            <th>Bank Name</th>
            <th>Account Number</th>
            <th>Category</th>
            <th>Rule</th>
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 && (
            <tr><td colSpan={5} className="py-10 text-center text-neutral-400 text-xs">
              No beneficiaries yet — add the people you pay.
            </td></tr>
          )}
          {rows.map((b) => (
            <tr key={b.id} className="border-b border-neutral-50 hover:bg-neutral-50">
              <td className="py-3">
                <Link to={`/destination/beneficiary/${b.id}`} className="font-medium hover:text-blue-600">
                  {b.name}
                </Link>
                {b.account_name && (
                  <div className="text-[10px] text-neutral-400">{b.account_name}</div>
                )}
              </td>
              <td className="text-neutral-600">{b.bank_name}</td>
              <td className="font-mono text-xs">{b.account_number_masked}</td>
              <td className="text-neutral-500 capitalize">{b.category}</td>
              <td>
                {b.linked_rule ? (
                  <span className="text-[10px] bg-blue-50 text-blue-600 px-2 py-0.5 rounded-full">Rule active</span>
                ) : (
                  <span className="text-[10px] bg-neutral-100 text-neutral-500 px-2 py-0.5 rounded-full">No rule</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function WalletModal({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  return (
    <div className="fixed inset-0 bg-black/50 grid place-items-center p-4 z-50" onClick={onClose}>
      <div className="bg-white rounded-2xl w-full max-w-md p-6" onClick={(e) => e.stopPropagation()}>
        <div className="flex justify-between">
          <h3 className="font-semibold">Create New Wallet</h3>
          <button onClick={onClose} className="text-neutral-400">✕</button>
        </div>
        {error && <div className="mt-3 text-sm text-red-600 bg-red-50 rounded-lg px-3 py-2">{error}</div>}
        <form
          className="mt-4 space-y-3 text-sm"
          onSubmit={async (e) => {
            e.preventDefault()
            setBusy(true)
            const fd = new FormData(e.currentTarget)
            try {
              const w = await apiPost<{ id: string }>('/wallets', {
                name: fd.get('name'),
                category: fd.get('category'),
                target_amount_minor: fd.get('target') ? Math.round(Number(fd.get('target')) * 100) : null,
                accent_color: fd.get('color') || '#22C55E',
              })
              navigate(`/destination/wallet/${w.id}`)
            } catch (err) {
              setError(err instanceof ApiError ? err.message : 'Failed')
            } finally {
              setBusy(false)
            }
          }}
        >
          <input name="name" required placeholder="Wallet name *"
            className="w-full border border-neutral-200 rounded-lg px-3 py-2.5" />
          <div className="grid grid-cols-2 gap-3">
            <select name="category" className="border border-neutral-200 rounded-lg px-3 py-2.5">
              {['savings', 'emergency', 'rent', 'bills', 'education', 'travel', 'investment', 'other'].map((c) => (
                <option key={c} value={c} className="capitalize">{c}</option>
              ))}
            </select>
            <select name="color" className="border border-neutral-200 rounded-lg px-3 py-2.5">
              <option value="#22C55E">Green</option>
              <option value="#EF4444">Red</option>
              <option value="#8B5CF6">Purple</option>
              <option value="#2563EB">Blue</option>
            </select>
          </div>
          <input name="target" type="number" min="1" placeholder="Budget target amount (₦) — optional"
            className="w-full border border-neutral-200 rounded-lg px-3 py-2.5" />
          <div className="flex gap-3">
            <button type="button" onClick={onClose} className="flex-1 border border-neutral-200 rounded-lg py-2.5">
              Save
            </button>
            <button disabled={busy} className="flex-1 bg-blue-600 text-white rounded-lg py-2.5 font-medium">
              {busy ? '…' : 'Create'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

function BeneficiaryModal({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient()
  const [error, setError] = useState('')
  const [resolved, setResolved] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const { data: banks } = useQuery({
    queryKey: ['banks'],
    queryFn: () =>
      apiGet<{ banks: { code: string; name: string }[] }>('/beneficiaries/banks').catch(() => ({
        banks: [
          { code: '058', name: 'GTBank' },
          { code: '033', name: 'UBA' },
          { code: '044', name: 'Access Bank' },
          { code: '232', name: 'Sterling Bank' },
          { code: '076', name: 'Polaris Bank' },
          { code: '057', name: 'Fidelity Bank' },
          { code: '011', name: 'First Bank' },
          { code: '035', name: 'Wema Bank' },
          { code: '234', name: 'Zenith Bank' },
          { code: '050', name: 'Ecobank' },
        ],
      })),
  })

  return (
    <div className="fixed inset-0 bg-black/50 grid place-items-center p-4 z-50" onClick={onClose}>
      <div className="bg-white rounded-2xl w-full max-w-md p-6" onClick={(e) => e.stopPropagation()}>
        <div className="flex justify-between">
          <h3 className="font-semibold">Add Recipient/Beneficiary</h3>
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
              await apiPost('/beneficiaries', {
                name: fd.get('name'),
                category: fd.get('category'),
                bank_code: fd.get('bank'),
                account_number: fd.get('account'),
                narration: fd.get('narration') || null,
              })
              qc.invalidateQueries({ queryKey: ['beneficiaries'] })
              onClose()
            } catch (err) {
              setError(err instanceof ApiError ? err.message : 'Failed to add beneficiary')
            } finally {
              setBusy(false)
            }
          }}
        >
          <input name="name" required placeholder="Beneficiary name *"
            className="w-full border border-neutral-200 rounded-lg px-3 py-2.5" />
          <div className="grid grid-cols-2 gap-3">
            <select name="bank" required className="border border-neutral-200 rounded-lg px-3 py-2.5">
              <option value="">Bank *</option>
              {(banks?.banks ?? []).map((b) => (
                <option key={b.code} value={b.code}>{b.name}</option>
              ))}
            </select>
            <select name="category" className="border border-neutral-200 rounded-lg px-3 py-2.5">
              {['family', 'personal', 'rent', 'utilities', 'education', 'bills', 'other'].map((c) => (
                <option key={c} value={c} className="capitalize">{c}</option>
              ))}
            </select>
          </div>
          <div>
            <input
              name="account" required pattern="\d{10}" maxLength={10} inputMode="numeric"
              placeholder="Account number (10 digits) *"
              className="w-full border border-neutral-200 rounded-lg px-3 py-2.5"
              onBlur={async (e) => {
                const acct = e.target.value
                const bank = (document.getElementsByName('bank')[0] as HTMLSelectElement)?.value
                if (acct.length === 10 && bank) {
                  try {
                    const r = await apiGet<{ account_name: string }>(
                      `/beneficiaries/resolve?bank_code=${bank}&account_number=${acct}`,
                    )
                    setResolved(r.account_name)
                  } catch {
                    setResolved(null)
                  }
                }
              }}
            />
            {resolved && (
              <div className="mt-1 text-xs text-emerald-600 bg-emerald-50 rounded px-2 py-1 inline-block">
                ✓ {resolved}
              </div>
            )}
          </div>
          <input name="narration" placeholder="Payment narration / reference note (optional)"
            className="w-full border border-neutral-200 rounded-lg px-3 py-2.5" />
          <div className="flex gap-3">
            <button type="button" onClick={onClose} className="flex-1 border border-neutral-200 rounded-lg py-2.5">
              Save
            </button>
            <button disabled={busy} className="flex-1 bg-blue-600 text-white rounded-lg py-2.5 font-medium">
              {busy ? 'Verifying…' : 'Save Beneficiary'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
