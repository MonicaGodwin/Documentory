import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { apiGet, apiPost, clearTokens, setTokens } from '../lib/api'

export interface User {
  id: string
  first_name: string
  last_name: string
  email: string
  email_verified: boolean
  kyc_status: string
  country: string | null
  phone: string | null
  expected_salary_day: number | null
  role: string
  created_at: string
}

interface AuthResult {
  user: User
  tokens: { access_token: string; refresh_token: string }
  requires_verification: boolean
}

interface AuthState {
  user: User | null
  loading: boolean
  login: (email: string, password: string) => Promise<AuthResult>
  register: (input: {
    first_name: string
    last_name: string
    email: string
    password: string
    confirm_password: string
  }) => Promise<User>
  verifyEmail: (email: string, code: string) => Promise<AuthResult>
  refreshUser: () => Promise<void>
  logout: () => void
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)

  const refreshUser = useCallback(async () => {
    try {
      const me = await apiGet<User>('/auth/me')
      setUser(me)
    } catch {
      setUser(null)
    }
  }, [])

  useEffect(() => {
    const hasToken = !!localStorage.getItem('ps_access')
    if (!hasToken) {
      setLoading(false)
      return
    }
    refreshUser().finally(() => setLoading(false))
  }, [refreshUser])

  const login = useCallback(async (email: string, password: string) => {
    const res = await apiPost<AuthResult>('/auth/login', { email, password }, )
    setTokens(res.tokens.access_token, res.tokens.refresh_token)
    setUser(res.user)
    return res
  }, [])

  const register = useCallback(
    async (input: {
      first_name: string
      last_name: string
      email: string
      password: string
      confirm_password: string
    }) => {
      const user = await apiPost<User>('/auth/register', input)
      return user
    },
    [],
  )

  const verifyEmail = useCallback(async (email: string, code: string) => {
    const res = await apiPost<AuthResult>('/auth/verify-email', { email, code })
    setTokens(res.tokens.access_token, res.tokens.refresh_token)
    setUser(res.user)
    return res
  }, [])

  const logout = useCallback(() => {
    clearTokens()
    setUser(null)
  }, [])

  return (
    <AuthContext.Provider
      value={{ user, loading, login, register, verifyEmail, refreshUser, logout }}
    >
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth outside AuthProvider')
  return ctx
}
