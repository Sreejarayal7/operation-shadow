import { api } from './api'

export interface RecentEvidence {
  id: string
  case_id: string
  case_code: string
  title: string
  evidence_type: string
  status: string
  created_at: string
}

export interface RecentDecision {
  link_id: string
  case_id: string
  case_code: string
  status: string
  decided_at: string
}

export interface DashboardStats {
  active_cases: number
  archived_cases: number
  evidence_total: number
  evidence_by_status: Record<string, number>
  entities_total: number
  entities_by_type: Record<string, number>
  links_by_status: Record<string, number>
  recent_evidence: RecentEvidence[]
  recent_decisions: RecentDecision[]
}

export async function fetchDashboardStats(): Promise<DashboardStats> {
  const { data } = await api.get<DashboardStats>('/dashboard/stats')
  return data
}