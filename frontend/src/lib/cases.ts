import { api } from './api'

export type CaseStatus = 'active' | 'archived'
export type CaseRole = 'owner' | 'analyst' | 'viewer'

export interface CaseItem {
  id: string
  case_code: string
  title: string
  description: string | null
  status: CaseStatus
  created_by: string
  created_at: string
  updated_at: string
  my_role: CaseRole
}

export interface CaseList {
  items: CaseItem[]
  total: number
  limit: number
  offset: number
}

export interface Member {
  user_id: string
  email: string
  full_name: string
  case_role: CaseRole
  added_at: string
}

export interface CaseListParams {
  q?: string
  status?: CaseStatus
  limit?: number
  offset?: number
}

export interface CaseChanges {
  title?: string
  description?: string | null
  status?: CaseStatus
}

export async function fetchCases(params: CaseListParams): Promise<CaseList> {
  const { data } = await api.get<CaseList>('/cases', {
    params: { ...params, q: params.q || undefined },
  })
  return data
}

export async function fetchCase(caseId: string): Promise<CaseItem> {
  const { data } = await api.get<CaseItem>(`/cases/${caseId}`)
  return data
}

export async function createCase(body: {
  title: string
  description?: string
}): Promise<CaseItem> {
  const { data } = await api.post<CaseItem>('/cases', body)
  return data
}

export async function updateCase(caseId: string, changes: CaseChanges): Promise<CaseItem> {
  const { data } = await api.patch<CaseItem>(`/cases/${caseId}`, changes)
  return data
}

export async function fetchMembers(caseId: string): Promise<Member[]> {
  const { data } = await api.get<Member[]>(`/cases/${caseId}/members`)
  return data
}

export async function addMember(
  caseId: string,
  email: string,
  caseRole: 'analyst' | 'viewer',
): Promise<Member> {
  const { data } = await api.post<Member>(`/cases/${caseId}/members`, {
    email,
    case_role: caseRole,
  })
  return data
}

export async function removeMember(caseId: string, userId: string): Promise<void> {
  await api.delete(`/cases/${caseId}/members/${userId}`)
}