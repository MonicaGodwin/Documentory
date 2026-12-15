import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, apiGet, apiPost } from '../lib/api'
import { formatDateTime, naira, percent } from '../lib/format'
import { StatusBadge } from './Dashboard'

interface WalletDetailData {
  id: string
  name: string
  category: string
  description: string | null
  target_amount_minor: number | null
  target_progress: number | null
  accent_color: string
  balance_minor: number
  total_allocated_minor: number
  total_moved_back_minor: number
  created_at: string
  linked_rule: {
    id: string
    name: string
    method: string
    amount_minor: number | null
    percent_bps: number | null
    priority: number
    status: string
  } | null
  activity: {
    reference: string
    type: string
    status: string
    amount_minor: number
    description: string | null
    created_at: string
  }[]
}

export default function WalletDetail() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const [moving, setMoving] = useState(false)
  const [error, setError] = useState('')

  const { data: w } = useQuery({
    queryKey: ['wallet', id],
    queryFn: () => apiGet<WalletDetailData>(`/wallets/${id}`),
    enabled: !!id,
  })

  if (!w) return <div className="text-sm text-neutral-400">Loading wallet…</div>

  const deleteWallet = async () => {
    if (!confirm(`Delete wallet "${w.name}"?`)) return
    try {
      await fetch(`/api/wallets/${id}`, {
        method: 'DELETE',
        headers: { Authorization: `Bearer ${localStorage.getItem('ps_access')}` },
      })
      qc.invalidateQueries({ queryKey: ['wallets'] })
      navigate('/destination')
    } catch {
      setError('Could not delete wallet')
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap justify-between items-center gap-3">
        <div>
          <Link to="/destination" className="text-sm text-neutral-500 hover:text-neutral-800">
            ‹ Destinations
          </Link>
          <h1 className="text-lg font-semibold">{w.name}</h1>
        </div>
        <div className="flex gap-2">
          <button
            onClick={deleteWallet}
            className="border border-neutral-200 text-sm rounded-lg px-4 py-2 hover:bg-neutral-50"
          >
            Edit Wallet
          </button>
          <button
            onClick={() => setMoving(true)}
            className="bg-blue-600 text-white text-sm font-medium rounded-lg px-4 py-2"
          >
            Move
          </button>
        </div>
      </div>

      {error && <div className="text-sm text-red-600 bg-red-50 rounded-lg px-4 py-2">{error}</div>}

      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <InfoCard label="Available Balance" value={naira(w.balance_minor)} sub="Available in wallet" />
        <InfoCard label="Total Allocated" value={naira(w.total_allocated_minor)} sub="Cumulative salary split" />
        <InfoCard label="Total Moved back" value={naira(w.total_moved_back_minor)} sub="Transferred to main salary" />
        <div className="bg-white border border-neutral-200 rounded-xl p-4">
          <div className="text-xs text-neutral-500">Goal Progress</div>
          {w.target_amount_minor ? (
            <>
              <div className="mt-2 text-xl font-semibold">
                {Math.round((w.target_progress ?? 0) * 100)}%
              </div>
              <div className="mt-2 h-2 bg-neutral-100 rounded-full overflow-hidden">
                <div
                  className="h-full rounded-full"
                  style={{
                    width: `${Math.min(100, (w.target_progress ?? 0) * 100)}%`,
                    background: w.accent_color,
                  }}
                />
              </div>
              <div className="text-[10px] text-neutral-400 mt-1">
                Target: {naira(w.target_amount_minor)}
              </div>
            </>
          ) : (
            <div className="mt-3 text-sm text-neutral-400">No target set</div>
          )}
        </div>
      </div>

      {/* linked rule */}
      <div className="bg-white border border-neutral-200 rounded-xl p-5 flex flex-wrap justify-between items-center gap-4">
        <div>
          <div className="text-xs text-neutral-500">Linked Rule</div>
          {w.linked_rule ? (
            <>
              <div className="text-sm font-medium mt-1">{w.linked_rule.name}</div>
              <div className="text-xs text-neutral-500">
                Allocation Method & Value:{' '}
                <span className="font-semibold text-neutral-800">
                  {w.linked_rule.method === 'fixed'
                    ? naira(w.linked_rule.amount_minor ?? 0)
                    : percent(w.linked_rule.percent_bps ?? 0)}
                </span>{' '}
                · Priority {w.linked_rule.priority}
              </div>
            </>
          ) : (
            <div className="text-sm text-neutral-400 mt-1">No rule yet for this wallet</div>
          )}
        </div>
        <Link
          to="/split-rules"
          className="border border-blue-600 text-blue-600 text-sm font-medium rounded-lg px-4 py-2 hover:bg-blue-50"
        >
          {w.linked_rule ? 'Reconfigure Rule' : 'Create Rule'}
        </Link>
      </div>

      {/* activity */}
      <div className="bg-white border border-neutral-200 rounded-xl p-5">
        <h2 className="text-sm font-semibold">Wallet Transaction History</h2>
        <table className="w-full text-sm mt-3">
          <thead>
            <tr className="text-left text-xs text-neutral-400 border-b border-neutral-100">
              <th className="py-2">Reference</th>
              <th>Date</th>
              <th>Status</th>
              <th className="text-right">Amount</th>
            </tr>
          </thead>
          <tbody>
            {w.activity.length === 0 && (
              <tr><td colSpan={4} className="py-8 text-center text-neutral-400 text-xs">No activity yet.</td></tr>
            )}
            {w.activity.map((a) => (
              <tr key={a.reference} className="border-b border-neutral-50">
                <td className="py-2.5 font-mono text-xs">{a.reference}</td>
                <td className="text-xs text-neutral-500">{formatDateTime(a.created_at)}</td>
                <td><StatusBadge status={a.status} /></td>
                <td className={`text-right font-medium ${a.type === 'wallet_to_salary' ? 'text-red-600' : 'text-emerald-600'}`}>
                  {a.type === 'wallet_to_salary' ? '−' : '+'}{naira(a.amount_minor)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {moving && (
        <MoveModal
          walletId={w.id}
          balance={w.balance_minor}
          onClose={() => setMoving(false)}
          onDone={() => {
            setMoving(false)
            qc.invalidateQueries({ queryKey: ['wallet', id] })
            qc.invalidateQueries({ queryKey: ['dashboard'] })
          }}
        />
      )}
    </div>
  )
}

function InfoCard({ label, value, sub }: { label: string; value: string; sub: string }) {
  return (
    <div className="bg-white border border-neutral-200 rounded-xl p-4">
      <div className="text-xs text-neutral-500">{label}</div>
      <div className="mt-1 text-xl font-semibold">{value}</div>
      <div className="text-[10px] text-neutral-400 mt-1">{sub}</div>
    </div>
  )
}

function MoveModal({
  walletId, balance, onClose, onDone,
}: { walletId: string; balance: number; onClose: () => void; onDone: () => void }) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  return (
    <div className="fixed inset-0 bg-black/50 grid place-items-center p-4 z-50" onClick={onClose}>
      <div className="bg-white rounded-2xl w-full max-w-sm p-6" onClick={(e) => e.stopPropagation()}>
        <h3 className="font-semibold">Move to Salary Account</h3>
        <p className="text-xs text-neutral-500 mt-1">
          Available in wallet: {naira(balance)}
        </p>
        {error && <div className="mt-3 text-sm text-red-600 bg-red-50 rounded-lg px-3 py-2">{error}</div>}
        <form
          className="mt-4 space-y-3"
          onSubmit={async (e) => {
            e.preventDefault()
            setBusy(true)
            setError('')
            const amount = Math.round(Number(new FormData(e.currentTarget).get('amount')) * 100)
            try {
              await apiPost(`/wallets/${walletId}/move`, { amount_minor: amount })
              onDone()
            } catch (err) {
              setError(err instanceof ApiError ? err.message : 'Move failed')
            } finally {
              setBusy(false)
            }
          }}
        >
          <input
            name="amount" required type="number" min="0.01" step="0.01" max={balance / 100}
            placeholder="Amount (₦)"
            className="w-full border border-neutral-200 rounded-lg px-3 py-2.5 text-sm"
          />
          <div className="flex gap-3">
            <button type="button" onClick={onClose} className="flex-1 border border-neutral-200 rounded-lg py-2.5 text-sm">
              Cancel
            </button>
            <button disabled={busy} className="flex-1 bg-blue-600 text-white rounded-lg py-2.5 text-sm font-medium">
              {busy ? 'Moving…' : 'Move'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
