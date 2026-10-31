import { api } from './api'
import type { User } from './api'

export interface SessionItem {
  id: string
  created_at: string
  expires_at: string
  current: boolean
}

export async function updateProfile(fullName: string): Promise<User> {
  const { data } = await api.patch<User>('/account/profile', { full_name: fullName })
  return data
}

export async function changePassword(currentPassword: string, newPassword: string): Promise<void> {
  await api.post('/account/password', {
    current_password: currentPassword,
    new_password: newPassword,
  })
}

export async function fetchSessions(): Promise<SessionItem[]> {
  const { data } = await api.get<{ items: SessionItem[] }>('/auth/sessions')
  return data.items
}

export async function revokeOtherSessions(): Promise<number> {
  const { data } = await api.post<{ revoked: number }>('/auth/sessions/revoke-others')
  return data.revoked
}