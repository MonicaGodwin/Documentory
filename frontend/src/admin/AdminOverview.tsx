import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { apiGet } from '../lib/api'
import { formatDate, naira } from '../lib/format'
import { StatusBadge } from '../pages/Dashboard'

interface Stats {
  total_users: number
  verified_users: number
  unverified_users: number
  pending_verification: number
  total_salary_paid_minor: number
  payees: number
}

export default function AdminOverview() {
  const { data: stats } = useQuery({
    queryKey: ['admin-stats'],
    queryFn: () => apiGet<Stats>('/admin/stats'),
    refetchInterval: 15000,
  })
  const { data: users } = useQuery({
    queryKey: ['admin-users', 'recent'],
    queryFn: () => apiGet<{ users: AdminUserRow[]; total: number }>('/admin/users?page_size=6'),
  })
  const { data: txns } = useQuery({
    queryKey: ['admin-txns'],
    queryFn: () => apiGet<{ transactions: AdminTxn[]; total: number }>('/admin/transactions?page_size=6'),
  })

  const cards = [
    { label: 'Total Users', value: String(stats?.total_users ?? '—'), sub: 'Enrolled Employees', link: '/admin/users' },
    {
      label: 'Verified Users',
      value: String(stats?.verified_users ?? '—'),
      sub: stats?.total_users
        ? `${Math.round((stats.verified_users / stats.total_users) * 100)}% verification rate`
        : 'verification rate',
    },
    {
      label: 'Pending Verification',
      value: String(stats?.pending_verification ?? '—'),
      sub: 'Pending compliance ID review',
    },
    {
      label: 'Total Salary Paid',
      value: naira(stats?.total_salary_paid_minor ?? 0),
      sub: `disbursed to ${stats?.payees ?? 0} employees`,
    },
  ]

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-lg font-semibold">Good Afternoon, Admin!</h1>
        <p className="text-xs text-neutral-400">{new Date().toLocaleDateString('en-GB', {
          weekday: 'long', day: 'numeric', month: 'long', year: 'numeric',
        })}</p>
      </div>

      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {cards.map((c) => (
          <div key={c.label} className="bg-white border border-neutral-200 rounded-xl p-4">
            <div className="flex justify-between items-center">
              <span className="text-xs text-neutral-500">{c.label}</span>
              <span className="text-neutral-300">›</span>
            </div>
            <div className="mt-2 text-xl font-semibold">{c.value}</div>
            <div className="text-[11px] text-neutral-400 mt-1">{c.sub}</div>
            {c.link && (
              <Link to={c.link} className="text-[11px] text-blue-600 mt-1 inline-block">
                Browse/view all
              </Link>
            )}
          </div>
        ))}
      </div>

      <div className="grid lg:grid-cols-2 gap-4">
        {/* recent users */}
        <div className="bg-white border border-neutral-200 rounded-xl p-5">
          <div className="flex justify-between items-center">
            <h2 className="text-sm font-semibold">Recent Users</h2>
            <Link to="/admin/users" className="text-xs text-blue-600">View all ›</Link>
          </div>
          <table className="w-full text-sm mt-3">
            <thead>
              <tr className="text-left text-xs text-neutral-400 border-b border-neutral-100">
                <th className="py-2">Employee</th>
                <th>Joined</th>
                <th>Verification</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {(users?.users ?? []).map((u) => (
                <tr key={u.id} className="border-b border-neutral-50">
                  <td className="py-2.5">
                    <Link to={`/admin/users/${u.id}`} className="font-medium hover:text-blue-600">
                      {u.name}
                    </Link>
                    <div className="text-[10px] text-neutral-400">{u.email}</div>
                  </td>
                  <td className="text-xs text-neutral-500">{formatDate(u.joined)}</td>
                  <td>
                    <span
                      className={`text-[10px] px-2 py-0.5 rounded-full ${
                        u.kyc_status === 'approved'
                          ? 'bg-emerald-50 text-emerald-600'
                          : 'bg-amber-50 text-amber-600'
                      }`}
                    >
                      {u.kyc_status === 'approved' ? 'Verified' : u.kyc_status.replace('_', ' ')}
                    </span>
                  </td>
                  <td className="text-xs text-emerald-600">Active</td>
                </tr>
              ))}
              {(users?.users ?? []).length === 0 && (
                <tr><td colSpan={4} className="py-8 text-center text-neutral-400 text-xs">
                  No users yet.
                </td></tr>
              )}
            </tbody>
          </table>
          <div className="mt-3 text-[11px] text-neutral-400">
            Showing {users?.users.length ?? 0} of {users?.total ?? 0} activity entries
          </div>
        </div>

        {/* recent salary payments */}
        <div className="bg-white border border-neutral-200 rounded-xl p-5">
          <div className="flex justify-between items-center">
            <h2 className="text-sm font-semibold">Recent Salary payment</h2>
            <Link to="/admin/users" className="text-xs text-blue-600">View Full Ledger ›</Link>
          </div>
          <table className="w-full text-sm mt-3">
            <thead>
              <tr className="text-left text-xs text-neutral-400 border-b border-neutral-100">
                <th className="py-2">Employee</th>
                <th>Pay ID</th>
                <th>Status</th>
                <th className="text-right">Amount</th>
              </tr>
            </thead>
            <tbody>
              {(txns?.transactions ?? []).map((t) => (
                <tr key={t.reference} className="border-b border-neutral-50">
                  <td className="py-2.5 text-sm">{t.user}</td>
                  <td className="font-mono text-[11px] text-neutral-500">{t.reference}</td>
                  <td><StatusBadge status={t.status} /></td>
                  <td className="text-right font-medium">{naira(t.amount_minor)}</td>
                </tr>
              ))}
              {(txns?.transactions ?? []).length === 0 && (
                <tr><td colSpan={4} className="py-8 text-center text-neutral-400 text-xs">
                  No salary payments yet.
                </td></tr>
              )}
            </tbody>
          </table>
          <div className="mt-3 text-[11px] text-neutral-400">
            Showing {txns?.transactions.length ?? 0} of {txns?.total ?? 0} activity entries
          </div>
        </div>
      </div>
    </div>
  )
}

export interface AdminUserRow {
  id: string
  name: string
  email: string
  country: string | null
  joined: string
  kyc_status: string
  kyc_method: string | null
  salary_account: { bank_name: string | null; account_number_masked: string; status: string } | null
  expected_salary_day: number | null
  total_paid_minor: number
  payin_eligible: boolean
}

export interface AdminTxn {
  reference: string
  user: string
  user_id: string
  amount_minor: number
  status: string
  created_at: string
}
