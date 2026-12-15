import { useMemo, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { apiDelete, ApiError, apiGet, apiPatch, apiPost } from '../lib/api'
import { formatDateTime, naira, percent } from '../lib/format'

interface Rule {
  id: string
  name: string
  destination_type: 'wallet' | 'beneficiary'
  destination_id: string
  destination_name: string
  method: 'fixed' | 'percentage'
  amount_minor: number | null
  percent_bps: number | null
  priority: number
  status: string
  allocated_this_month_minor: number
  created_at: string
}

interface Dest {
  id: string
  name: string
  linked_rule?: { id: string } | null
}

export default function SplitRules() {
  const qc = useQueryClient()
  const [filter, setFilter] = useState<'all' | 'active' | 'paused'>('all')
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState('')

  const { data } = useQuery({
    queryKey: ['rules', filter],
    queryFn: () => apiGet<{ rules: Rule[] }>(`/rules${filter !== 'all' ? `?status=${filter}` : ''}`),
  })
  const { data: dash } = useQuery({
    queryKey: ['dashboard'],
    queryFn: () => apiGet<{ salary_account: { balance_minor: number }; split_allocation_minor: number; rule_count: number }>('/dashboard'),
  })
  const rules = data?.rules ?? []
  const baseline = dash?.salary_account.balance_minor ?? 0
  const allocated = dash?.split_allocation_minor ?? 0
  const unallocated = Math.max(0, baseline - allocated)
  const progress = baseline > 0 ? Math.min(100, Math.round((allocated / baseline) * 100)) : 0

  const legend = useMemo(() => rules.map((r) => r.destination_name), [rules])

  const togglePause = async (r: Rule) => {
    try {
      await apiPatch(`/rules/${r.id}`, {
        status: r.status === 'active' ? 'paused' : 'active',
      })
      qc.invalidateQueries({ queryKey: ['rules'] })
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Failed')
    }
  }

  const remove = async (r: Rule) => {
    if (!confirm(`Delete rule "${r.name}"? History is preserved.`)) return
    await apiDelete(`/rules/${r.id}`)
    qc.invalidateQueries({ queryKey: ['rules'] })
  }

  return (
    <div className="space-y-5">
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-lg font-semibold">Split Rules</h1>
          <p className="text-xs text-neutral-400">Dashboard / Split Rules</p>
        </div>
        <button
          onClick={() => setCreating(true)}
          className="bg-blue-600 hover:bg-blue-500 text-white text-sm font-medium rounded-lg px-4 py-2.5"
        >
          + Add New Rule
        </button>
      </div>

      {error && <div className="text-sm text-red-600 bg-red-50 rounded-lg px-4 py-2">{error}</div>}

      {/* salary baseline card */}
      <div className="bg-blue-50/60 border border-blue-100 rounded-xl p-5">
        <div className="flex flex-wrap justify-between gap-4">
          <div>
            <div className="text-xs text-neutral-500">Monthly Salary Baseline</div>
            <div className="text-2xl font-semibold mt-0.5">{naira(baseline)}</div>
          </div>
          <div className="flex gap-8 text-sm">
            <div>
              <div className="text-xs text-neutral-500">Total Allocated</div>
              <div className="font-semibold">{naira(allocated)}</div>
            </div>
            <div>
              <div className="text-xs text-neutral-500">Spend Account Remainder</div>
              <div className="font-semibold text-emerald-600">{naira(unallocated)}</div>
            </div>
          </div>
        </div>
        <div className="mt-4 flex items-center gap-3">
          <span className="text-xs font-medium text-blue-700 whitespace-nowrap">
            Allocation Progress: {progress}% of Salary
          </span>
          <div className="flex-1 h-3 rounded-full bg-white border border-blue-100 overflow-hidden flex">
            {rules.map((r, i) => {
              const share =
                baseline > 0
                  ? ((r.amount_minor ?? ((r.percent_bps ?? 0) * baseline) / 10_000) / baseline) * 100
                  : 0
              const colors = ['#2563EB', '#10B981', '#F59E0B', '#8B5CF6', '#EF4444', '#06B6D4']
              return (
                <div
                  key={r.id}
                  title={`${r.destination_name}: ${share.toFixed(1)}%`}
                  style={{ width: `${Math.max(0, share)}%`, background: colors[i % colors.length] }}
                />
              )
            })}
          </div>
          <span className="text-xs text-neutral-500 whitespace-nowrap">{naira(unallocated)} unallocated</span>
        </div>
        <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-neutral-600">
          {legend.map((name, i) => {
            const colors = ['#2563EB', '#10B981', '#F59E0B', '#8B5CF6', '#EF4444', '#06B6D4']
            return (
              <span key={`${name}-${i}`} className="flex items-center gap-1.5">
                <span className="w-2 h-2 rounded-full" style={{ background: colors[i % colors.length] }} />
                {name}
              </span>
            )
          })}
          <span className="flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-neutral-300" /> Spend Balance
          </span>
        </div>
      </div>

      {/* rules table */}
      <div className="bg-white border border-neutral-200 rounded-xl p-5">
        <div className="flex flex-wrap justify-between items-center gap-3">
          <h2 className="text-sm font-semibold">All Salary Rules</h2>
          <div className="flex items-center gap-3">
            <div className="flex gap-1 text-xs bg-neutral-100 rounded-lg p-1">
              {(['all', 'active', 'paused'] as const).map((f) => (
                <button
                  key={f}
                  onClick={() => setFilter(f)}
                  className={`px-3 py-1.5 rounded-md capitalize ${
                    filter === f ? 'bg-white shadow-sm font-medium' : 'text-neutral-500'
                  }`}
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
                <th className="py-2">Rule Name</th>
                <th>Destination</th>
                <th>Method</th>
                <th>Date Created</th>
                <th>Allocated This Month</th>
                <th className="text-right">Action</th>
              </tr>
            </thead>
            <tbody>
              {rules.length === 0 && (
                <tr>
                  <td colSpan={6} className="py-10 text-center text-neutral-400 text-xs">
                    No rules yet — create your first split rule to start allocating salary.
                  </td>
                </tr>
              )}
              {rules.map((r) => (
                <tr key={r.id} className="border-b border-neutral-50 hover:bg-neutral-50">
                  <td className="py-3 font-medium">{r.name}</td>
                  <td className="text-neutral-600">
                    {r.destination_name}
                    <span className="text-[10px] text-neutral-400 ml-1 capitalize">({r.destination_type})</span>
                  </td>
                  <td>{r.method === 'fixed' ? naira(r.amount_minor ?? 0) : percent(r.percent_bps ?? 0)}</td>
                  <td className="text-xs text-neutral-500">{formatDateTime(r.created_at)}</td>
                  <td className="font-medium">{naira(r.allocated_this_month_minor)}</td>
                  <td>
                    <div className="flex justify-end gap-2 text-xs">
                      <button
                        onClick={() => togglePause(r)}
                        className="border border-neutral-200 rounded px-2 py-1 hover:bg-neutral-50"
                        title={r.status === 'active' ? 'Pause' : 'Resume'}
                      >
                        {r.status === 'active' ? '⏸' : '▶'}
                      </button>
                      <button
                        onClick={() => remove(r)}
                        className="border border-neutral-200 rounded px-2 py-1 text-red-500 hover:bg-red-50"
                        title="Delete"
                      >
                        🗑
                      </button>
                      <span
                        className={`px-2 py-1 rounded text-[10px] capitalize ${
                          r.status === 'active' ? 'bg-emerald-50 text-emerald-600' : 'bg-amber-50 text-amber-600'
                        }`}
                      >
                        {r.status}
                      </span>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="mt-3 text-xs text-neutral-400">
          Showing {rules.length} of {rules.length} activity entries
        </div>
      </div>

      {creating && (
        <CreateRuleModal
          onClose={() => setCreating(false)}
          onCreated={() => {
            setCreating(false)
            qc.invalidateQueries({ queryKey: ['rules'] })
            qc.invalidateQueries({ queryKey: ['dashboard'] })
          }}
        />
      )}
    </div>
  )
}

function CreateRuleModal({ onClose, onCreated }: { onClose: () => void; onCreated: () => void }) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [destType, setDestType] = useState<'wallet' | 'beneficiary'>('wallet')
  const [method, setMethod] = useState<'fixed' | 'percentage'>('fixed')

  const { data: wallets } = useQuery({
    queryKey: ['wallets'],
    queryFn: () => apiGet<{ wallets: Dest[] }>('/wallets'),
  })
  const { data: bens } = useQuery({
    queryKey: ['beneficiaries'],
    queryFn: () => apiGet<{ beneficiaries: Dest[] }>('/beneficiaries').catch(() => ({ beneficiaries: [] as Dest[] })),
  })

  const options = destType === 'wallet' ? (wallets?.wallets ?? []) : (bens?.beneficiaries ?? [])

  return (
    <div className="fixed inset-0 bg-black/50 grid place-items-center p-4 z-50" onClick={onClose}>
      <div className="bg-white rounded-2xl w-full max-w-lg p-6 max-h-[90vh] overflow-y-auto" onClick={(e) => e.stopPropagation()}>
        <div className="flex justify-between items-center">
          <div>
            <h3 className="font-semibold">Create Split Rule</h3>
            <p className="text-xs text-neutral-500">
              Configure automatic distribution of incoming funds according to your preferences.
            </p>
          </div>
          <button onClick={onClose} className="text-neutral-400">✕</button>
        </div>
        {error && <div className="mt-3 text-sm text-red-600 bg-red-50 rounded-lg px-3 py-2">{error}</div>}

        <form
          className="mt-5 space-y-4 text-sm"
          onSubmit={async (e) => {
            e.preventDefault()
            setBusy(true)
            setError('')
            const fd = new FormData(e.currentTarget)
            try {
              await apiPost('/rules', {
                name: fd.get('name'),
                destination_type: destType,
                destination_id: fd.get('destination'),
                method,
                amount_minor: method === 'fixed' ? Math.round(Number(fd.get('amount')) * 100) : null,
                percent_bps: method === 'percentage' ? Math.round(Number(fd.get('amount')) * 100) : null,
                priority: Number(fd.get('priority')),
                status: 'active',
              })
              onCreated()
            } catch (err) {
              setError(err instanceof ApiError ? err.message : 'Failed to create rule')
            } finally {
              setBusy(false)
            }
          }}
        >
          <div className="grid grid-cols-3 gap-3">
            <div className="col-span-2">
              <label className="text-xs font-medium text-neutral-600">Rule Name *</label>
              <input name="name" required placeholder="e.g. Payment for gbese"
                className="mt-1 w-full border border-neutral-200 rounded-lg px-3 py-2.5" />
            </div>
            <div>
              <label className="text-xs font-medium text-neutral-600">Priority</label>
              <select name="priority" defaultValue="1" className="mt-1 w-full border border-neutral-200 rounded-lg px-3 py-2.5">
                {[1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((p) => (
                  <option key={p} value={p}>{p}</option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <label className="text-xs font-medium text-neutral-600">Destination Type *</label>
            <div className="mt-1 grid grid-cols-2 gap-3">
              {(
                [
                  ['wallet', 'Move to Wallet', 'Internal budget, savings account', '🏦'],
                  ['beneficiary', 'Send to Beneficiary', 'External bank payout', '💸'],
                ] as const
              ).map(([val, title, sub, icon]) => (
                <button
                  key={val}
                  type="button"
                  onClick={() => setDestType(val)}
                  className={`text-left border rounded-xl p-3 ${
                    destType === val ? 'border-blue-600 ring-1 ring-blue-600 bg-blue-50/40' : 'border-neutral-200'
                  }`}
                >
                  <div className="flex justify-between items-center">
                    <span className="font-medium">{icon} {title}</span>
                    <span
                      className={`w-4 h-4 rounded-full border-2 grid place-items-center ${
                        destType === val ? 'border-blue-600' : 'border-neutral-300'
                      }`}
                    >
                      {destType === val && <span className="w-2 h-2 rounded-full bg-blue-600" />}
                    </span>
                  </div>
                  <div className="text-[11px] text-neutral-500 mt-1">{sub}</div>
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="text-xs font-medium text-neutral-600">
              Select {destType === 'wallet' ? 'Wallet' : 'Beneficiary'} *
            </label>
            <select name="destination" required className="mt-1 w-full border border-neutral-200 rounded-lg px-3 py-2.5">
              <option value="">Choose…</option>
              {options.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name}
                  {o.linked_rule ? ' (has rule — will reconfigure)' : ''}
                </option>
              ))}
            </select>
            {options.length === 0 && (
              <p className="text-[11px] text-amber-600 mt-1">
                No {destType === 'wallet' ? 'wallets' : 'beneficiaries'} yet — create one from the Destination page first.
              </p>
            )}
          </div>

          <div>
            <label className="text-xs font-medium text-neutral-600">Allocation Method & Value *</label>
            <div className="mt-1 flex gap-1 text-xs bg-neutral-100 rounded-lg p-1 w-fit">
              {(
                [
                  ['fixed', 'Fix Amount (₦)'],
                  ['percentage', 'Percentage (%)'],
                ] as const
              ).map(([m, label]) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => setMethod(m)}
                  className={`px-4 py-1.5 rounded-md ${
                    method === m ? 'bg-white shadow-sm font-medium' : 'text-neutral-500'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
            <input
              name="amount" required min="0.01" step="0.01" type="number"
              placeholder={method === 'fixed' ? 'e.g. 30000' : 'e.g. 10 (=10%)'}
              className="mt-2 w-full border border-neutral-200 rounded-lg px-3 py-2.5"
            />
          </div>

          <div className="flex gap-3 pt-1">
            <button type="button" onClick={onClose} className="flex-1 border border-neutral-200 rounded-lg py-2.5">
              Cancel
            </button>
            <button disabled={busy || options.length === 0}
              className="flex-1 bg-blue-600 text-white rounded-lg py-2.5 font-medium disabled:opacity-60">
              {busy ? 'Activating…' : 'Activate Split Rule'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
