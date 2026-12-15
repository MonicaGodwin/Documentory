import { useEffect, useRef, useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'

const nav = [
  { to: '/dashboard', label: 'Dashboard' },
  { to: '/transactions', label: 'Transactions' },
  { to: '/destination', label: 'Destination' },
  { to: '/split-rules', label: 'Split Rules' },
]

/** Authenticated app shell — matches Figma header (logo, nav, search, bell, avatar). */
export default function AppLayout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [menu, setMenu] = useState(false)
  const menuRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) setMenu(false)
    }
    document.addEventListener('mousedown', onClick)
    return () => document.removeEventListener('mousedown', onClick)
  }, [])

  const initials = `${user?.first_name?.[0] ?? ''}${user?.last_name?.[0] ?? ''}`.toUpperCase()

  return (
    <div className="min-h-screen bg-neutral-50 text-neutral-900">
      <header className="sticky top-0 z-40 bg-white border-b border-neutral-200">
        <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <span className="w-7 h-7 rounded-full bg-blue-600 grid place-items-center text-white text-xs font-bold">✓</span>
            <span className="font-semibold tracking-tight">PaySplit</span>
          </div>
          <nav className="hidden md:flex items-center gap-1">
            {nav.map((n) => (
              <NavLink
                key={n.to}
                to={n.to}
                className={({ isActive }) =>
                  `px-4 py-2 text-sm rounded-lg ${
                    isActive
                      ? 'text-blue-600 font-medium bg-blue-50'
                      : 'text-neutral-600 hover:text-neutral-900 hover:bg-neutral-100'
                  }`
                }
              >
                {n.label}
              </NavLink>
            ))}
          </nav>
          <div className="flex items-center gap-3">
            <button className="text-neutral-500 hover:text-neutral-800" aria-label="Search">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" />
              </svg>
            </button>
            <button className="text-neutral-500 hover:text-neutral-800" aria-label="Notifications">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M6 8a6 6 0 0 1 12 0c0 7 3 7 3 9H3c0-2 3-2 3-9" />
                <path d="M10 21a2 2 0 0 0 4 0" />
              </svg>
            </button>
            <div className="relative" ref={menuRef}>
              <button
                onClick={() => setMenu((m) => !m)}
                className="flex items-center gap-2 text-sm"
              >
                <span className="w-8 h-8 rounded-full bg-blue-100 text-blue-700 grid place-items-center text-xs font-semibold">
                  {initials}
                </span>
                <span className="hidden sm:block">{user?.first_name}</span>
              </button>
              {menu && (
                <div className="absolute right-0 mt-2 w-64 bg-white border border-neutral-200 rounded-xl shadow-xl p-4 text-sm">
                  <div className="font-medium">
                    {user?.first_name} {user?.last_name}
                  </div>
                  <div className="text-xs text-neutral-500">Tier {user?.kyc_status === 'approved' ? 2 : 1}</div>
                  <div className="mt-3 space-y-1 text-xs text-neutral-600">
                    <div className="flex justify-between">
                      <span className="text-neutral-400">Email</span>
                      <span className="truncate max-w-[140px]">{user?.email}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-neutral-400">KYC</span>
                      <span
                        className={
                          user?.kyc_status === 'approved' ? 'text-emerald-600' : 'text-amber-600'
                        }
                      >
                        {user?.kyc_status?.replace('_', ' ')}
                      </span>
                    </div>
                  </div>
                  <div className="mt-4 flex gap-2">
                    <button
                      onClick={() => {
                        setMenu(false)
                        navigate('/settings')
                      }}
                      className="flex-1 bg-blue-600 text-white rounded-lg py-2 text-xs font-medium"
                    >
                      View Profile
                    </button>
                    <button
                      onClick={() => {
                        logout()
                        navigate('/')
                      }}
                      className="flex-1 border border-neutral-200 rounded-lg py-2 text-xs"
                    >
                      Log Out
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
        {/* mobile nav */}
        <nav className="md:hidden flex overflow-x-auto border-t border-neutral-100 px-2">
          {nav.map((n) => (
            <NavLink
              key={n.to}
              to={n.to}
              className={({ isActive }) =>
                `px-3 py-2.5 text-xs whitespace-nowrap ${
                  isActive ? 'text-blue-600 font-medium border-b-2 border-blue-600' : 'text-neutral-600'
                }`
              }
            >
              {n.label}
            </NavLink>
          ))}
        </nav>
      </header>
      <main className="max-w-7xl mx-auto px-6 py-6">
        <Outlet />
      </main>
    </div>
  )
}
