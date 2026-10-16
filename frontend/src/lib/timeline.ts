import { api } from './api'
import type { EntityType, EvidenceStatus, EvidenceType, TimeCertainty } from './evidence'

export interface TimelineEntity {
  id: string
  entity_type: EntityType
  label: string
}

export interface TimelineItem {
  id: string
  title: string
  evidence_type: EvidenceType
  event_time: string | null
  time_certainty: TimeCertainty
  time_warning: string | null
  location_text: string | null
  source: 'manual' | 'upload' | 'dataset' | 'synthetic'
  status: EvidenceStatus
  mention_count: number
  entities: TimelineEntity[]
  entities_truncated: boolean
}

export interface TimelineData {
  items: TimelineItem[]
  total: number
  undated_total: number
  limit: number
  offset: number
  filter_entity_ids: string[]
}

export interface TimelineParams {
  q?: string
  types?: EvidenceType
  entity_id?: string
  include_confirmed_group?: boolean
  date_from?: string
  date_to?: string
  include_undated: boolean
  order: 'asc' | 'desc'
  limit: number
  offset: number
}

export async function fetchTimeline(caseId: string, params: TimelineParams): Promise<TimelineData> {
  const { data } = await api.get<TimelineData>(`/cases/${caseId}/timeline`, {
    params: {
      ...params,
      q: params.q || undefined,
      include_confirmed_group: params.entity_id ? params.include_confirmed_group : undefined,
    },
  })
  return data
}