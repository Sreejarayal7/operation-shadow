import { api } from './api'
import type { EntityType } from './evidence'

export interface EntityListItem {
  id: string
  entity_type: EntityType
  canonical_value: string
  normalized_value: string
  mention_count: number
  evidence_count: number
}

export interface EntityList {
  items: EntityListItem[]
  total: number
  limit: number
  offset: number
}

export async function fetchEntityList(
  caseId: string,
  params: { q?: string; entity_type?: EntityType; limit?: number; offset?: number },
): Promise<EntityList> {
  const { data } = await api.get<EntityList>(`/cases/${caseId}/entities`, { params })
  return data
}