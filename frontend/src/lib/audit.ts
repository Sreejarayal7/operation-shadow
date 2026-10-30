import { api } from './api'

export interface AuditEvent {
  id: number
  action: string
  target_type: string | null
  target_id: string | null
  actor_email: string | null
  actor_name: string | null
  detail: Record<string, unknown>
  row_hash: string
  created_at: string
}

export interface AuditList {
  items: AuditEvent[]
  total: number
  limit: number
  offset: number
}

export interface ChainStatus {
  intact: boolean
  events_checked: number
}

export async function fetchAuditEvents(params: {
  action?: string
  limit?: number
  offset?: number
}): Promise<AuditList> {
  const { data } = await api.get<AuditList>('/audit/events', { params })
  return data
}

export async function verifyAuditChain(): Promise<ChainStatus> {
  const { data } = await api.get<ChainStatus>('/audit/verify')
  return data
}