import { api } from './api'
import type { Candidate, SourceMention } from './candidates'
import type { EntityType } from './evidence'

export type GraphEdgeKind = 'confirmed' | 'suggested' | 'rejected' | 'co_mention'

export interface GraphNode {
  id: string
  entity_type: EntityType
  label: string
  normalized_value: string
  mention_count: number
  evidence_count: number
  confirmed_links: number
  group: number | null
}

export interface GraphEdge {
  id: string
  source: string
  target: string
  kind: GraphEdgeKind
  status: string | null
  candidate_id: string | null
  relationship_id: string | null
  score: number | null
  weight: number | null
  evidence_ids: string[]
  decided_at: string | null
  note: string | null
}

export interface GraphData {
  nodes: GraphNode[]
  edges: GraphEdge[]
  total_nodes: number
  shown_nodes: number
  truncated: boolean
  groups: number
  skipped_evidence: number
}

export interface GraphParams {
  types?: EntityType[]
  include_suggestions: boolean
  include_cooccurrence: boolean
  max_nodes: number
}

export interface EntityDetail {
  id: string
  entity_type: EntityType
  canonical_value: string
  normalized_value: string
  mention_count: number
  evidence_count: number
  sources: SourceMention[]
  sources_truncated: boolean
  candidates: Candidate[]
}

export async function fetchGraph(caseId: string, params: GraphParams): Promise<GraphData> {
  const { data } = await api.get<GraphData>(`/cases/${caseId}/graph`, {
    params: {
      types: params.types?.join(',') || undefined,
      include_suggestions: params.include_suggestions,
      include_cooccurrence: params.include_cooccurrence,
      max_nodes: params.max_nodes,
    },
  })
  return data
}

export async function fetchEntity(caseId: string, entityId: string): Promise<EntityDetail> {
  const { data } = await api.get<EntityDetail>(`/cases/${caseId}/entities/${entityId}`)
  return data
}