import { Link, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { apiGet } from '../lib/api'
import { formatDateTime, naira, percent } from '../lib/format'
import { StatusBadge } from './Dashboard'

interface BeneficiaryDetailData {
  id: string
  name: string
  category: string
  bank_name: string
  account_number_masked: string
  account_name: string | null
  narration: string | null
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
  transfers: {
    reference: string
    status: string
    amount_minor: number
    description: string | null
    created_at: string
  }[]
}

export default function BeneficiaryDetail() {
  const { id } = useParams<{ id: string }>()
  const { data: b } = useQuery({
    queryKey: ['beneficiary', id],
    queryFn: () => apiGet<BeneficiaryDetailData>(`/beneficiaries/${id}`),
    enabled: !!id,
  })

  if (!b) return <div className="text-sm text-neutral-400">Loading beneficiary…</div>

  return (
    <div className="space-y-5">
      <div>
        <Link to="/destination" className="text-sm text-neutral-500 hover:text-neutral-800">
          ‹ Destinations
        </Link>
        <h1 className="text-lg font-semibold">{b.name}</h1>
      </div>

      <div className="grid lg:grid-cols-3 gap-4">
        <div className="space-y-4 lg:col-span-1">
          <div className="bg-white border border-neutral-200 rounded-xl p-5">
            <div className="text-xs text-neutral-500">Total Allocated</div>
            <div className="text-2xl font-semibold mt-1">
              {naira(
                b.transfers
                  .filter((t) => t.status === 'success')
                  .reduce((sum, t) => sum + t.amount_minor, 0),
              )}
            </div>
            <div className="text-[11px] text-neutral-400">Cumulative salary split</div>
          </div>

          <div className="bg-white border border-neutral-200 rounded-xl p-5">
            <div className="text-xs text-neutral-500">Linked Rule</div>
            {b.linked_rule ? (
              <>
                <div className="text-sm font-medium mt-1">{b.linked_rule.name}</div>
                <div className="text-xs text-neutral-500 mt-0.5">
                  Allocation Method & Value:{' '}
                  <span className="font-semibold text-neutral-800">
                    {b.linked_rule.method === 'fixed'
                      ? naira(b.linked_rule.amount_minor ?? 0)
                      : percent(b.linked_rule.percent_bps ?? 0)}
                  </span>
                  · Priority {b.linked_rule.priority}
                </div>
                <Link
                  to="/split-rules"
                  className="mt-3 block text-center border border-blue-600 text-blue-600 text-sm rounded-lg py-2 hover:bg-blue-50"
                >
                  Reconfigure Rule
                </Link>
              </>
            ) : (
              <>
                <div className="text-sm text-neutral-400 mt-1">No rule yet</div>
                <Link
                  to="/split-rules"
                  className="mt-3 block text-center bg-blue-600 text-white text-sm rounded-lg py-2"
                >
                  Create Rule
                </Link>
              </>
            )}
          </div>

          <div className="bg-white border border-neutral-200 rounded-xl p-5 text-sm space-y-2">
            <Row k="Account Number" v={b.account_number_masked} mono />
            <Row k="Account Name" v={b.account_name ?? '—'} />
            <Row k="Bank Name" v={b.bank_name} />
            <Row k="Category" v={b.category} capitalize />
            {b.narration && <Row k="Narration" v={b.narration} />}
            <Row k="Date added" v={formatDateTime(b.created_at)} />
          </div>
        </div>

        <div className="lg:col-span-2 bg-white border border-neutral-200 rounded-xl p-5">
          <h2 className="text-sm font-semibold">Transfer History</h2>
          <table className="w-full text-sm mt-3">
            <thead>
              <tr className="text-left text-xs text-neutral-400 border-b border-neutral-100">
                <th className="py-2">Reference</th>
                <th>Date</th>
                <th>Status</th>
                <th className="text-right">Amount</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {b.transfers.length === 0 && (
                <tr><td colSpan={5} className="py-10 text-center text-neutral-400 text-xs">
                  No transfers yet.
                </td></tr>
              )}
              {b.transfers.map((t) => (
                <tr key={t.reference} className="border-b border-neutral-50">
                  <td className="py-2.5 font-mono text-xs">{t.reference}</td>
                  <td className="text-xs text-neutral-500">{formatDateTime(t.created_at)}</td>
                  <td><StatusBadge status={t.status} /></td>
                  <td className="text-right font-medium text-red-600">−{naira(t.amount_minor)}</td>
                  <td className="text-right">
                    {t.status === 'success' && (
                      <a
                        href="#"
                        onClick={async (e) => {
                          e.preventDefault()
                          const token = localStorage.getItem('ps_access')
                          const res = await fetch(`/api/transactions/${t.reference}/receipt`, {
                            headers: token ? { Authorization: `Bearer ${token}` } : {},
                          })
                          if (res.ok) {
                            const blob = await res.blob()
                            const url = URL.createObjectURL(blob)
                            const a = document.createElement('a')
                            a.href = url
                            a.download = `receipt-${t.reference}.pdf`
                            a.click()
                            URL.revokeObjectURL(url)
                          }
                        }}
                        className="text-neutral-300 hover:text-blue-600"
                        title="Download receipt"
                      >
                        ⬇
                      </a>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}

function Row({ k, v, mono, capitalize }: { k: string; v: string; mono?: boolean; capitalize?: boolean }) {
  return (
    <div className="flex justify-between gap-4 border-b border-neutral-50 pb-1.5">
      <span className="text-neutral-500 text-xs">{k}</span>
      <span className={`text-right text-xs font-medium ${mono ? 'font-mono' : ''} ${capitalize ? 'capitalize' : ''}`}>
        {v}
      </span>
    </div>
  )
}
