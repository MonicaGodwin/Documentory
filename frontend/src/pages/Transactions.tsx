import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { apiGet } from '../lib/api'
import { formatDateTime, naira, txDirectionColor } from '../lib/format'
import { StatusBadge } from './Dashboard'

interface Txn {
  reference: string
  type: string
  status: string
  amount_minor: number
  description: string | null
  category: string | null
  destination_name: string | null
  destination_type: string | null
  failure_reason?: string | null
  created_at: string
  provider?: string | null
  provider_reference?: string | null
}

export default function Transactions() {
  const [q, setQ] = useState('')
  const [tab, setTab] = useState<'all' | 'wallet' | 'beneficiary'>('all')
  const [page, setPage] = useState(1)
  const [selected, setSelected] = useState<Txn | null>(null)

  const params = new URLSearchParams()
  if (q) params.set('q', q)
  if (tab !== 'all') params.set('destination', tab)
  params.set('page', String(page))

  const { data, isLoading } = useQuery({
    queryKey: ['transactions', q, tab, page],
    queryFn: () =>
      apiGet<{ transactions: Txn[]; total: number; page_size: number }>(
        `/transactions?${params.toString()}`,
      ),
  })

  const total = data?.total ?? 0
  const pages = Math.max(1, Math.ceil(total / (data?.page_size ?? 20)))

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap justify-between items-center gap-3">
        <div>
          <h1 className="text-lg font-semibold">Transactions</h1>
          <p className="text-xs text-neutral-400">Dashboard / Transactions</p>
        </div>
        <a
          href={`/api/transactions/export/statement?fmt=csv`}
          className="bg-blue-600 text-white text-sm font-medium rounded-lg px-4 py-2.5"
          onClick={async (e) => {
            e.preventDefault()
            const token = localStorage.getItem('ps_access')
            const res = await fetch('/api/transactions/export/statement?fmt=csv', {
              headers: token ? { Authorization: `Bearer ${token}` } : {},
            })
            const blob = await res.blob()
            const url = URL.createObjectURL(blob)
            const a = document.createElement('a')
            a.href = url
            a.download = 'paysplit-statement.csv'
            a.click()
            URL.revokeObjectURL(url)
          }}
        >
          ⬇ Export Statement CSV
        </a>
      </div>

      <div className="bg-white border border-neutral-200 rounded-xl p-5">
        <div className="flex flex-wrap justify-between items-center gap-3">
          <h2 className="text-sm font-semibold">Transaction & Splits History</h2>
          <div className="flex items-center gap-3">
            <input
              value={q}
              onChange={(e) => {
                setQ(e.target.value)
                setPage(1)
              }}
              placeholder="Search"
              className="border border-neutral-200 rounded-lg px-3 py-2 text-sm w-44"
            />
            <div className="flex gap-1 text-xs bg-neutral-100 rounded-lg p-1">
              {(['all', 'wallet', 'beneficiary'] as const).map((t) => (
                <button
                  key={t}
                  onClick={() => {
                    setTab(t)
                    setPage(1)
                  }}
                  className={`px-3 py-1.5 rounded-md capitalize ${
                    tab === t ? 'bg-white shadow-sm font-medium' : 'text-neutral-500'
                  }`}
                >
                  {t}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-neutral-400 border-b border-neutral-100">
                <th className="py-2">Reference</th>
                <th>Destination</th>
                <th>Category</th>
                <th>Date</th>
                <th>Status</th>
                <th className="text-right">Amount</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {isLoading && (
                <tr><td colSpan={7} className="py-8 text-center text-neutral-400 text-xs">Loading…</td></tr>
              )}
              {!isLoading && (data?.transactions ?? []).length === 0 && (
                <tr><td colSpan={7} className="py-10 text-center text-neutral-400 text-xs">No transactions found.</td></tr>
              )}
              {(data?.transactions ?? []).map((t) => (
                <tr
                  key={t.reference}
                  className="border-b border-neutral-50 hover:bg-neutral-50 cursor-pointer"
                  onClick={() => setSelected(t)}
                >
                  <td className="py-3 font-mono text-xs">{t.reference}</td>
                  <td className="font-medium">{t.destination_name ?? t.description}</td>
                  <td className="text-neutral-500">{t.category}</td>
                  <td className="text-xs text-neutral-500">{formatDateTime(t.created_at)}</td>
                  <td><StatusBadge status={t.status} /></td>
                  <td className={`text-right font-medium ${txDirectionColor(t.type, t.amount_minor)}`}>
                    {t.type === 'salary_received' ? '+' : '−'}
                    {naira(t.amount_minor)}
                  </td>
                  <td className="text-neutral-300 text-right">›</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="mt-4 flex justify-between items-center text-xs text-neutral-500">
          <span>
            Showing {data?.transactions.length ?? 0} of {total} activity entries
          </span>
          <div className="flex gap-1">
            <button
              disabled={page <= 1}
              onClick={() => setPage((p) => p - 1)}
              className="border border-neutral-200 rounded px-2 py-1 disabled:opacity-40"
            >
              ‹
            </button>
            {Array.from({ length: Math.min(5, pages) }, (_, i) => i + 1).map((p) => (
              <button
                key={p}
                onClick={() => setPage(p)}
                className={`w-7 h-7 rounded ${page === p ? 'bg-neutral-900 text-white' : 'border border-neutral-200'}`}
              >
                {p}
              </button>
            ))}
            <button
              disabled={page >= pages}
              onClick={() => setPage((p) => p + 1)}
              className="border border-neutral-200 rounded px-2 py-1 disabled:opacity-40"
            >
              ›
            </button>
          </div>
        </div>
      </div>

      {selected && <TxnDrawer txn={selected} onClose={() => setSelected(null)} />}
    </div>
  )
}

function TxnDrawer({ txn, onClose }: { txn: Txn; onClose: () => void }) {
  const [receiptMsg, setReceiptMsg] = useState('')
  const downloadReceipt = async () => {
    try {
      const token = localStorage.getItem('ps_access')
      const res = await fetch(`/api/transactions/${txn.reference}/receipt`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      })
      if (!res.ok) throw new Error()
      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `receipt-${txn.reference}.pdf`
      a.click()
      URL.revokeObjectURL(url)
    } catch {
      setReceiptMsg('Receipt unavailable for this transaction.')
    }
  }

  return (
    <div className="fixed inset-0 bg-black/40 flex justify-end z-50" onClick={onClose}>
      <div
        className="bg-white w-full max-w-md h-full p-6 overflow-y-auto shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex justify-between items-center">
          <h3 className="font-semibold">Transaction Details</h3>
          <button onClick={onClose} className="text-neutral-400">✕</button>
        </div>

        <div className="mt-6 text-center bg-neutral-50 rounded-xl p-6 border border-neutral-100">
          <div className="text-xs text-neutral-500">
            {txn.type === 'beneficiary_transfer' ? 'Total Disbursed Amount' : 'Amount'}
          </div>
          <div className="text-3xl font-semibold mt-1">{naira(txn.amount_minor)}</div>
          <div className="mt-2"><StatusBadge status={txn.status} /></div>
        </div>

        <dl className="mt-6 space-y-3 text-sm">
          {[
            ['Recipient / Destination', txn.destination_name ?? txn.description ?? '—'],
            ['Destination Type', txn.destination_type ?? txn.type.replace('_', ' ')],
            ['Reference', txn.reference],
            ['Category', txn.category ?? '—'],
            ['Timestamp', formatDateTime(txn.created_at)],
            ...(txn.provider_reference
              ? [['Provider Reference', `${txn.provider}: ${txn.provider_reference}`]]
              : []),
            ...(txn.failure_reason ? [['Failure reason', txn.failure_reason]] : []),
          ].map(([k, v]) => (
            <div key={k} className="flex justify-between gap-4 border-b border-neutral-50 pb-2">
              <dt className="text-neutral-500">{k}</dt>
              <dd className="font-medium text-right break-all">{v}</dd>
            </div>
          ))}
        </dl>

        {txn.status === 'success' && (
          <button
            onClick={downloadReceipt}
            className="mt-6 w-full border border-neutral-200 rounded-lg py-2.5 text-sm font-medium hover:bg-neutral-50"
          >
            ⬇ Export Receipt (PDF)
          </button>
        )}
        {receiptMsg && <p className="mt-2 text-xs text-red-500">{receiptMsg}</p>}
      </div>
    </div>
  )
}
