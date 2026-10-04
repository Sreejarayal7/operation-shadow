import axios, { AxiosError } from 'axios'
import type { InternalAxiosRequestConfig } from 'axios'

export interface User {
  id: string
  email: string
  full_name: string
  role: string
  created_at: string
}

export interface TokenResponse {
  access_token: string
  token_type: string
  user: User
}

// Use "localhost" (not 127.0.0.1) so the browser treats the page and the API as the
// same site and sends the refresh cookie.
export const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

// The access token lives only in this variable, never in localStorage.
let accessToken: string | null = null

export function setAccessToken(token: string | null) {
  accessToken = token
}

export const api = axios.create({
  baseURL: API_URL,
  withCredentials: true, // lets the browser send the httpOnly refresh cookie
})

api.interceptors.request.use((config) => {
  if (accessToken) {
    config.headers.Authorization = `Bearer ${accessToken}`
  }
  return config
})

// One shared refresh call, so simultaneous 401s do not each use the one-time refresh token.
let refreshInFlight: Promise<TokenResponse> | null = null

export function refreshSession(): Promise<TokenResponse> {
  if (!refreshInFlight) {
    refreshInFlight = api
      .post<TokenResponse>('/auth/refresh')
      .then((response) => {
        setAccessToken(response.data.access_token)
        return response.data
      })
      .finally(() => {
        refreshInFlight = null
      })
  }
  return refreshInFlight
}

type RetriableConfig = InternalAxiosRequestConfig & { _retried?: boolean }

const AUTH_PATHS = ['/auth/login', '/auth/register', '/auth/refresh', '/auth/logout']

api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const original = error.config as RetriableConfig | undefined
    const isAuthCall = AUTH_PATHS.some((path) => original?.url?.includes(path))

    if (error.response?.status === 401 && original && !original._retried && !isAuthCall) {
      original._retried = true
      try {
        await refreshSession()
        return api(original)
      } catch {
        setAccessToken(null)
      }
    }
    return Promise.reject(error)
  },
)

// Pulls a readable message out of a FastAPI error response.
export function errorMessage(error: unknown, fallback = 'Something went wrong.'): string {
  if (axios.isAxiosError(error)) {
    if (!error.response) return 'Cannot reach the server. Is the backend running?'
    const detail = error.response.data?.detail
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail) && detail.length > 0) return 'Please check the details you entered.'
  }
  return fallback
}