import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { api, refreshSession, setAccessToken } from '../../lib/api'
import type { TokenResponse, User } from '../../lib/api'
import { queryClient } from '../../lib/queryClient'

type Status = 'loading' | 'authenticated' | 'anonymous'

interface AuthContextValue {
  user: User | null
  status: Status
  login: (email: string, password: string) => Promise<void>
  register: (email: string, fullName: string, password: string) => Promise<void>
  logout: () => Promise<void>
  updateUser: (user: User) => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [status, setStatus] = useState<Status>('loading')

  // On page load, try to restore the session from the httpOnly refresh cookie.
  useEffect(() => {
    let cancelled = false
    refreshSession()
      .then((data) => {
        if (cancelled) return
        setUser(data.user)
        setStatus('authenticated')
      })
      .catch(() => {
        if (cancelled) return
        setStatus('anonymous')
      })
    return () => {
      cancelled = true
    }
  }, [])

  const login = useCallback(async (email: string, password: string) => {
    const { data } = await api.post<TokenResponse>('/auth/login', { email, password })
    queryClient.clear() // never show a previous user's cached data
    setAccessToken(data.access_token)
    setUser(data.user)
    setStatus('authenticated')
  }, [])

  const register = useCallback(
    async (email: string, fullName: string, password: string) => {
      await api.post('/auth/register', { email, full_name: fullName, password })
      await login(email, password)
    },
    [login],
  )

  const logout = useCallback(async () => {
    try {
      await api.post('/auth/logout')
    } finally {
      // Even if the request fails, forget the session on this device.
      queryClient.clear()
      setAccessToken(null)
      setUser(null)
      setStatus('anonymous')
    }
  }, [])

  const updateUser = useCallback((next: User) => {
    setUser(next)
  }, [])

  const value = useMemo(
    () => ({ user, status, login, register, logout, updateUser }),
    [user, status, login, register, logout, updateUser],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext)
  if (!context) {
    throw new Error('useAuth must be used inside <AuthProvider>')
  }
  return context
}